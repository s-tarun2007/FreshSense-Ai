"""Exercise the running service with two isolated accounts and a genuine produce photo."""

import io
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import httpx
from PIL import Image, ImageDraw, ImageFont

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8787")
ROOT = Path(__file__).resolve().parents[1]
user = httpx.Client(base_url=BASE, trust_env=False, timeout=45)
other = httpx.Client(base_url=BASE, trust_env=False, timeout=45)


def expect(response, status):
    assert response.status_code == status, (
        response.request.method,
        str(response.url),
        response.status_code,
        response.text[:600],
    )
    return response


def account(client):
    credentials = {
        "email": f"qa-{uuid4()}@example.test",
        "password": "verify-" + str(uuid4()),
    }
    expect(client.post("/api/auth/register", json=credentials), 201)
    return credentials


def checks():
    expect(user.get("/api/health"), 200)
    expect(user.get("/api/batches"), 401)
    credentials = account(user)
    expect(user.post("/api/auth/logout"), 200)
    expect(user.get("/api/me"), 401)
    expect(user.post("/api/auth/login", json=credentials), 200)
    assert user.get("/api/me").json()["email"] == credentials["email"]
    account(other)
    print("PASS authentication and session lifecycle", flush=True)
    item = {
        "name": "Banana lot",
        "zone": "Bay 1",
        "crop": "banana",
        "expiry": "2024-01-20",
        "request_id": str(uuid4()),
        "max_temp_c": 14,
    }
    batch = expect(user.post("/api/batches", json=item), 201).json()["id"]
    expect(user.post("/api/batches", json=item), 201)
    expect(user.post("/api/batches", json={**item, "name": "Different"}), 409)
    second = {**item, "request_id": str(uuid4()), "expiry": None, "crop": "other"}
    second_id = expect(user.post("/api/batches", json=second), 201).json()["id"]
    assert [x["id"] for x in user.get("/api/batches").json()] == [batch, second_id]
    print("PASS inventory, retry handling, FEFO", flush=True)
    device = expect(
        user.post("/api/devices", json={"name": "ESP QA", "zone": "Bay 1"}), 201
    ).json()
    headers = {"Authorization": "Bearer " + device["token"]}
    sample = {
        "event_id": str(uuid4()),
        "measured": (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat(),
        "temp_c": 20,
        "humidity_pct": 54,
        "gas_ohm": 20001,
        "mq135_adc": 270,
    }
    expect(user.post("/api/telemetry", json=sample), 401)
    expect(user.post("/api/telemetry", json=sample, headers=headers), 201)
    expect(user.post("/api/telemetry", json=sample, headers=headers), 201)
    expect(
        user.post(
            "/api/telemetry", json={**sample, "humidity_pct": 110}, headers=headers
        ),
        422,
    )
    assert len(user.get("/api/readings").json()) == 1
    expect(user.delete("/api/devices/" + device["id"]), 200)
    expect(user.post("/api/telemetry", json=sample, headers=headers), 401)
    print(
        "PASS device registration, range checks, persistence, idempotency and revocation",
        flush=True,
    )
    photo = (
        "banana.webp",
        (ROOT / "frontend/public/banana.webp").read_bytes(),
        "image/webp",
    )
    body = {"request_id": str(uuid4())}
    path = f"/api/batches/{batch}/scans"
    expect(other.post(path, data=body, files={"photo": photo}), 404)
    expect(user.post(path, data=body, files={"photo": ("bad.jpg", b"broken")}), 422)
    scan = expect(user.post(path, data=body, files={"photo": photo}), 201).json()
    assert (
        scan["vision"]["status"] == "inferred"
        and scan["vision"]["model"] == "MobileNetV2"
    )
    assert scan["sensor"]["temp_c"] == 20 and len(scan["reasons"]) >= 2
    expect(user.post(path, data=body, files={"photo": photo}), 201)
    assert len(user.get("/api/scans").json()) == 1
    assert other.get("/api/scans").json() == []
    img = "/api/scans/" + scan["id"] + "/photo"
    expect(other.get(img), 404)
    assert expect(user.get(img), 200).content.startswith(b"\xff\xd8")
    note = {"note": "Moved to inspection shelf"}
    expect(user.post("/api/scans/" + scan["id"] + "/review", json=note), 200)
    assert (
        user.get("/api/scans", params={"batch": batch}).json()[0]["review"]["note"]
        == note["note"]
    )
    unsupported = expect(
        user.post(
            f"/api/batches/{second_id}/scans",
            data={"request_id": str(uuid4())},
            files={"photo": photo},
        ),
        201,
    ).json()
    assert unsupported["vision"]["status"] == "unsupported"
    print(
        "PASS photo inference, zone context, alert review, ID isolation and image recovery",
        scan["vision"],
        flush=True,
    )
    image = Image.new("RGB", (750, 150), "white")
    draw = ImageDraw.Draw(image)
    draw.text(
        (20, 32), "LOT 142 BANANA", fill="black", font=ImageFont.load_default(size=54)
    )
    out = io.BytesIO()
    image.save(out, "PNG")
    text = expect(
        user.post("/api/ocr", files={"photo": ("label.png", out.getvalue())}), 200
    ).json()["text"]
    assert "142" in text and "BANANA" in text, text
    print("PASS OCR on known label text", flush=True)
    followup = expect(
        user.post(path, data={"request_id": str(uuid4())}, files={"photo": photo}), 201
    ).json()
    assert followup["comparison"]["baseline_id"] == scan["id"]
    assert 0 <= followup["comparison"]["colour_distance"] <= 1
    assert user.get("/api/summary").json() == {"observations": 3, "open_alerts": 2}
    assert len(user.get("/api/alerts").json()) == 2
    print(
        "PASS longitudinal photo comparison, open queue and workspace totals",
        flush=True,
    )
    result = user.get("/api/products/3017620422003")
    if result.status_code == 503:
        print("BLOCKED live product catalogue", result.text, flush=True)
    else:
        product = expect(result, 200).json()
        assert product["name"] and product["source"] == "Open Food Facts"
        print("PASS live food catalogue", product, flush=True)
    expect(user.get("/api/products/not-a-code"), 422)
    expect(
        user.post("/api/auth/logout", headers={"Origin": "https://invalid.example"}),
        403,
    )
    return credentials, batch, scan["id"]


if __name__ == "__main__":
    checks()
