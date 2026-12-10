import hashlib
import hmac
import os
import secrets
from datetime import timedelta
from uuid import uuid4

from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from .store import db, now

router = APIRouter(prefix="/api")
oauth = OAuth()
google_enabled = all(
    os.getenv(k)
    for k in (
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "PUBLIC_URL",
        "SESSION_SECRET",
    )
)
if google_enabled:
    oauth.register(
        "google",
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        client_kwargs={"scope": "openid email profile"},
    )


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=2**15,
        r=8,
        p=1,
        maxmem=64 * 1024**2,
    ).hex()


def session(request: Request):
    token = request.cookies.get("fs_session", "")
    entry = db().sessions.find_one({"_id": digest(token), "expires": {"$gt": now()}})
    if not entry:
        raise HTTPException(401, "Sign in to your workspace.")
    return entry["owner"]


def sign_in(user, response):
    token = secrets.token_urlsafe(32)
    db().sessions.insert_one(
        {"_id": digest(token), "owner": user, "expires": now() + timedelta(days=14)}
    )
    response.set_cookie(
        "fs_session",
        token,
        max_age=14 * 86400,
        httponly=True,
        samesite="lax",
        secure=os.getenv("COOKIE_SECURE") == "1",
        path="/",
    )


class Credentials(BaseModel):
    email: str = Field(
        min_length=3, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    )
    password: str = Field(min_length=10, max_length=160)


@router.post("/auth/register", status_code=201)
def register(data: Credentials, response: Response):
    email = data.email.lower()
    salt = secrets.token_hex(16)
    user = {
        "_id": str(uuid4()),
        "identity": "local/" + email,
        "email": email,
        "salt": salt,
        "hash": password_hash(data.password, salt),
    }
    try:
        db().users.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(409, "This email already has a workspace.")
    sign_in(user["_id"], response)
    return {"email": email}


@router.post("/auth/login")
def login(data: Credentials, response: Response):
    email = data.email.lower()
    window = int(now().timestamp()) // 300
    key = f"{digest(email)}/{window}"
    attempts = db().logins.find_one_and_update(
        {"_id": key},
        {
            "$inc": {"count": 1},
            "$setOnInsert": {"expires": now() + timedelta(minutes=6)},
        },
        upsert=True,
        return_document=True,
    )
    if attempts["count"] > 12:
        raise HTTPException(429, "Too many attempts. Try again in five minutes.")
    user = db().users.find_one({"identity": "local/" + email})
    candidate = password_hash(data.password, user["salt"] if user else "00" * 16)
    if not user or not hmac.compare_digest(candidate, user["hash"]):
        raise HTTPException(401, "Email or password is incorrect.")
    sign_in(user["_id"], response)
    return {"email": email}


@router.get("/auth/google")
async def google(request: Request):
    if not google_enabled:
        raise HTTPException(503, "Google sign-in is unconfigured.")
    return await oauth.google.authorize_redirect(
        request, os.environ["PUBLIC_URL"].rstrip("/") + "/api/auth/callback"
    )


@router.get("/auth/callback")
async def callback(request: Request):
    if not google_enabled:
        raise HTTPException(503, "Google sign-in is unconfigured.")
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as exc:
        raise HTTPException(401, "Google sign-in could not be verified.") from exc
    profile = token.get("userinfo", {})
    if not profile.get("email_verified") or not profile.get("sub"):
        raise HTTPException(401, "A verified Google identity is required.")
    user = db().users.find_one_and_update(
        {"identity": "google/" + profile["sub"]},
        {"$setOnInsert": {"_id": str(uuid4())}, "$set": {"email": profile["email"]}},
        upsert=True,
        return_document=True,
    )
    response = RedirectResponse("/", status_code=303)
    sign_in(user["_id"], response)
    return response


@router.get("/me")
def me(owner=Depends(session)):
    return {"email": db().users.find_one({"_id": owner})["email"]}


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    db().sessions.delete_one({"_id": digest(request.cookies.get("fs_session", ""))})
    response.delete_cookie("fs_session", path="/")
    return {"ok": True}
