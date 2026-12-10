import os
import hashlib
import secrets
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import (
    Query,
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.middleware.sessions import SessionMiddleware

from . import auth, vision
from .auth import digest, session
from .store import db, now, prepare

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo(os.getenv("WORKSPACE_TIMEZONE", "Asia/Kolkata"))


@asynccontextmanager
async def lifespan(app):
    prepare()
    yield


app = FastAPI(title="FreshSense AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET") or secrets.token_hex(32),
    session_cookie="fs_oauth",
    https_only=os.getenv("COOKIE_SECURE") == "1",
)
app.include_router(auth.router)


@app.middleware("http")
async def origin_check(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("HEAD", "GET", "OPTIONS") and origin:
        public = os.getenv("PUBLIC_URL", "").rstrip("/")
        if origin != public and (
            public or urlsplit(origin).netloc != request.headers.get("host")
        ):
            return JSONResponse(
                {"detail": "Unexpected request origin."}, status_code=403
            )
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(PyMongoError)
async def db_failure(request, exc):
    return JSONResponse(
        {"detail": "Database unavailable. Retry shortly."}, status_code=503
    )


@app.get("/api/health")
def health():
    db().command("ping")
    return {
        "status": "ready",
        "database": "mongodb",
        "google": bool(auth.google_enabled),
        "checkpoint_present": vision.PATH.is_file(),
        "crops": vision.CROPS,
    }


Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Barcode = Annotated[str, StringConstraints(pattern=r"^(?:[0-9]{8}|[0-9]{12,14})$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Batch(Input):
    request_id: UUID
    name: Name
    zone: Name
    crop: Literal[
        "apple", "banana", "bitter gourd", "capsicum", "orange", "tomato", "other"
    ]
    expiry: date | None = None
    lot: str = Field(default="", max_length=80)
    barcode: Barcode | None = None
    max_temp_c: float | None = Field(default=None, ge=-50, le=100)


class Device(Input):
    name: Name
    zone: Name


class Reading(Input):
    event_id: UUID
    measured: AwareDatetime
    temp_c: float | None = Field(default=None, ge=-50, le=100)
    humidity_pct: float | None = Field(default=None, ge=0, le=100)
    gas_ohm: float | None = Field(default=None, gt=0, le=1e10)
    mq135_adc: int | None = Field(default=None, ge=0, le=4095)

    @model_validator(mode="after")
    def valid_sample(self):
        if all(
            x is None
            for x in (self.temp_c, self.humidity_pct, self.gas_ohm, self.mq135_adc)
        ):
            raise ValueError("Include at least one measured channel.")
        if self.measured > now() + timedelta(minutes=2):
            raise ValueError("Check the device clock.")
        return self


class Review(Input):
    note: Name


def public(row):
    return {
        k: v
        for k, v in row.items()
        if k not in {"owner", "_id", "photo", "token_hash", "fingerprint"}
    }


def owned(collection, owner, key):
    row = collection.find_one({"owner": owner, "id": key})
    if not row:
        raise HTTPException(404, "Record unavailable.")
    return row


def insert_once(collection, key, row, fingerprint):
    row.update(_id=key, fingerprint=fingerprint)
    try:
        collection.insert_one(row)
        return public(row)
    except DuplicateKeyError:
        prev = collection.find_one({"_id": key})
        if prev["fingerprint"] != fingerprint:
            raise HTTPException(409, "Request ID already used with different data.")
        return public(prev)


@app.post("/api/batches", status_code=201)
def intake(data: Batch, owner=Depends(session)):
    fields = data.model_dump(mode="json", exclude={"request_id"})
    key = str(data.request_id)
    row = dict(fields, id=key, owner=owner, created=now())
    return insert_once(
        db().batches, f"{owner}/{key}", row, digest(data.model_dump_json())
    )


@app.get("/api/batches")
def inventory(owner=Depends(session)):
    rows = [public(x) for x in db().batches.find({"owner": owner})]
    today = now().astimezone(TZ).date().isoformat()
    for row in rows:
        row["past_date"] = bool(row["expiry"] and row["expiry"] < today)
    return sorted(
        rows, key=lambda x: (x["expiry"] is None, x["expiry"] or "", x["created"])
    )


@app.get("/api/products/{code}")
def product(code: Barcode, owner=Depends(session)):
    cached = db().products.find_one({"_id": code, "expires": {"$gt": now()}})
    if cached:
        return cached["product"]
    try:
        res = httpx.get(
            f"https://world.openfoodfacts.org/api/v2/product/{code}.json",
            params={"fields": "product_name,brands"},
            timeout=10,
            follow_redirects=True,
            headers={
                "User-Agent": "FreshSenseAI/0.1 (https://github.com/s-tarun2007/FreshSense-Ai)"
            },
        )
        if res.status_code == 404:
            raise HTTPException(404, "Barcode unknown. Enter the name manually.")
        res.raise_for_status()
        j = res.json()
        if j.get("status") != 1:
            raise HTTPException(404, "Barcode unknown. Enter the name manually.")
        payload = {
            "barcode": code,
            "name": j["product"].get("product_name", ""),
            "brands": j["product"].get("brands", ""),
            "source": "Open Food Facts",
        }
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise HTTPException(
            503, "Food catalogue unavailable. Manual intake is available."
        ) from exc
    db().products.update_one(
        {"_id": code},
        {"$set": {"product": payload, "expires": now() + timedelta(days=1)}},
        upsert=True,
    )
    return payload


def photo_bytes(photo):
    return photo.file.read(vision.MAX_BYTES + 1)


@app.post("/api/ocr")
def ocr(photo: UploadFile = File(...), owner=Depends(session)):
    return {"text": vision.label_text(vision.decode(photo_bytes(photo)))}


@app.post("/api/devices", status_code=201)
def add_device(data: Device, owner=Depends(session)):
    token = secrets.token_urlsafe(32)
    row = {
        "_id": digest(token),
        "id": str(uuid4()),
        **data.model_dump(),
        "owner": owner,
        "created": now(),
    }
    db().devices.insert_one(row)
    return dict(public(row), token=token)


@app.get("/api/devices")
def devices(owner=Depends(session)):
    return [public(x) for x in db().devices.find({"owner": owner})]


@app.delete("/api/devices/{key}")
def revoke_device(key: str, owner=Depends(session)):
    if not db().devices.delete_one({"id": key, "owner": owner}).deleted_count:
        raise HTTPException(404, "Device unavailable.")
    return {"ok": True}


@app.post("/api/telemetry", status_code=201)
def telemetry(data: Reading, authorization: str = Header(default="")):
    device = (
        db().devices.find_one({"_id": digest(authorization.removeprefix("Bearer "))})
        if authorization.startswith("Bearer ")
        else None
    )
    if not device:
        raise HTTPException(401, "Valid device token required.")
    key = f"{device['id']}/{data.event_id}"
    row = dict(
        data.model_dump(exclude={"event_id"}),
        id=str(data.event_id),
        owner=device["owner"],
        device=device["id"],
        zone=device["zone"],
        received=now(),
    )
    return insert_once(db().readings, key, row, digest(data.model_dump_json()))


@app.get("/api/readings")
def readings(owner=Depends(session)):
    return [
        public(x)
        for x in db().readings.find({"owner": owner}).sort("measured", -1).limit(100)
    ]


@app.post("/api/batches/{key}/scans", status_code=201)
def scan(
    key: str,
    request_id: UUID = Form(...),
    photo: UploadFile = File(...),
    owner=Depends(session),
):
    batch = owned(db().batches, owner, key)
    raw = photo_bytes(photo)
    fingerprint = hashlib.sha256(key.encode() + raw).hexdigest()
    scan_id = str(request_id)
    doc_id = f"{owner}/{scan_id}"
    existing = db().scans.find_one({"_id": doc_id})
    if existing:
        if fingerprint != existing["fingerprint"]:
            raise HTTPException(409, "Scan ID already used.")
        return public(existing)
    image = vision.decode(raw)
    instant = now()
    result = vision.classify(image, batch["crop"])
    reading = db().readings.find_one(
        {
            "owner": owner,
            "zone": batch["zone"],
            "measured": {"$gte": instant - timedelta(minutes=15), "$lte": instant},
        },
        sort=[("measured", -1)],
    )
    reasons = []
    if batch["expiry"] and batch["expiry"] < instant.astimezone(TZ).date().isoformat():
        reasons.append("Printed date has passed")
    if result["label"] == "stale-looking":
        reasons.append("Image model flagged stale-looking produce")
    if (
        reading
        and reading.get("temp_c") is not None
        and batch["max_temp_c"] is not None
        and reading["temp_c"] > batch["max_temp_c"]
    ):
        reasons.append("Zone temperature exceeds this batch’s configured limit")
    baseline = db().scans.find_one(
        {"owner": owner, "batch": key},
        projection={"photo": 1, "id": 1},
        sort=[("created", 1), ("id", 1)],
    )
    comparison = None
    if baseline:
        comparison = {
            "baseline_id": baseline["id"],
            "colour_distance": vision.colour_distance(image, baseline["photo"]),
        }
    row = {
        "comparison": comparison,
        "owner": owner,
        "id": scan_id,
        "batch": key,
        "name": batch["name"],
        "created": instant,
        "vision": result,
        "zone": batch["zone"],
        "sensor": public(reading) if reading else None,
        "reasons": reasons,
        "review": None,
        "photo": vision.jpeg(image),
    }
    return insert_once(db().scans, doc_id, row, fingerprint)


@app.get("/api/scans")
def scans(
    batch: str | None = None, offset: int = Query(0, ge=0), owner=Depends(session)
):
    query = {"owner": owner}
    if batch:
        query["batch"] = batch
    return [
        public(x)
        for x in db()
        .scans.find(query, {"photo": 0})
        .sort([("created", -1), ("id", -1)])
        .skip(offset)
        .limit(200)
    ]


@app.get("/api/summary")
def summary(owner=Depends(session)):
    return {
        "observations": db().scans.count_documents({"owner": owner}),
        "open_alerts": db().scans.count_documents(
            {"owner": owner, "reasons.0": {"$exists": True}, "review": None}
        ),
    }


@app.get("/api/alerts")
def alerts(owner=Depends(session)):
    return [
        public(x)
        for x in db()
        .scans.find(
            {"owner": owner, "reasons.0": {"$exists": True}, "review": None},
            {"photo": 0},
        )
        .sort("created", -1)
    ]


@app.get("/api/scans/{key}/photo")
def photo(key: str, owner=Depends(session)):
    return Response(owned(db().scans, owner, key)["photo"], media_type="image/jpeg")


@app.post("/api/scans/{key}/review")
def review(key: str, data: Review, owner=Depends(session)):
    row = db().scans.find_one_and_update(
        {"owner": owner, "id": key, "review": None},
        {"$set": {"review": {"note": data.note, "at": now()}}},
        projection={"photo": 0},
        return_document=True,
    )
    if not row:
        previous = owned(db().scans, owner, key)
        if previous["review"] and previous["review"]["note"] == data.note:
            return public(previous)
        raise HTTPException(409, "This observation already has an inspection note.")
    return public(row)


if (ROOT / "frontend/dist").exists():
    app.mount(
        "/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="frontend"
    )
