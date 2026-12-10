import os
from datetime import datetime, timezone
from functools import lru_cache
from pymongo import MongoClient


def now():
    return datetime.now(timezone.utc)


@lru_cache(maxsize=1)
def db():
    credentials = {}
    if os.getenv("MONGO_USER"):
        credentials = {
            "username": os.environ["MONGO_USER"],
            "password": os.environ["MONGO_PASSWORD"],
            "authSource": os.getenv("MONGO_DB", "freshsense"),
        }
    uri = os.getenv("MONGO_URI") or os.getenv("MONGODB_URI")
    if not uri and os.getenv("VERCEL") == "1":
        raise RuntimeError("Connect a MongoDB database to the Vercel project.")
    client = MongoClient(
        uri or "mongodb://127.0.0.1:27017",
        tz_aware=True,
        serverSelectionTimeoutMS=4500,
        **credentials,
    )
    return client[os.getenv("MONGO_DB", "freshsense")]


def prepare():
    d = db()
    d.users.create_index("identity", unique=True)
    d.sessions.create_index("expires", expireAfterSeconds=0)
    d.batches.create_index([("owner", 1), ("expiry", 1)])
    d.scans.create_index([("owner", 1), ("batch", 1), ("created", -1)])
    d.readings.create_index([("owner", 1), ("zone", 1), ("measured", -1)])
    d.products.create_index("expires", expireAfterSeconds=0)
    d.logins.create_index("expires", expireAfterSeconds=0)
