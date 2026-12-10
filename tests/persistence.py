"""Start the API and MongoDB, write real evidence, restart both, and read it back."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from verify import checks

ROOT = Path(__file__).resolve().parents[1]


def wait_ready():
    with httpx.Client(trust_env=False) as client:
        for _ in range(90):
            try:
                if client.get(
                    os.environ["BASE_URL"] + "/api/health", timeout=2
                ).is_success:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
    raise RuntimeError("Timed out starting test services")


def stop(process):
    process.terminate()
    process.wait(timeout=45)


if __name__ == "__main__":
    from verify import user

    # Run with a disposable database directory; never touch a developer's database.
    binary = os.getenv("MONGOD") or shutil.which("mongod")
    if not binary:
        sys.exit("Set MONGOD to a local MongoDB server executable")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        os.environ.update(
            MONGO_URI=f"mongodb://127.0.0.1:{port}",
            MONGO_DB="freshsense_test",
            BASE_URL=str(user.base_url).rstrip("/"),
        )
        api_port = user.base_url.port or 80
        db_cmd = [
            binary,
            "--dbpath",
            temp,
            "--bind_ip",
            "127.0.0.1",
            "--port",
            str(port),
            "--nounixsocket",
            "--setParameter",
            "diagnosticDataCollectionEnabled=false",
            "--logpath",
            str(folder / "mongo.log"),
        ]
        api_cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(api_port),
        ]
        for cycle in range(2):
            mongo = subprocess.Popen(db_cmd, stdout=subprocess.DEVNULL)
            api_proc = subprocess.Popen(api_cmd, cwd=ROOT, stdout=subprocess.DEVNULL)
            try:
                wait_ready()
                if cycle == 0:
                    credentials, batch_id, scan_id = checks()
                    img = user.get(f"/api/scans/{scan_id}/photo").content
                else:
                    assert user.get("/api/me").json()["email"] == credentials["email"]
                    rows = user.get("/api/scans", params={"batch": batch_id}).json()
                    restored = next(row for row in rows if row["id"] == scan_id)
                    assert (
                        len(rows) == 2
                        and restored["review"]["note"] == "Moved to inspection shelf"
                    )
                    assert rows[0]["vision"]["status"] == "inferred"
                    assert user.get(f"/api/scans/{scan_id}/photo").content == img
                    assert len(user.get("/api/readings").json()) == 1
                    print(
                        "PASS sessions, batches, photo bytes, inference, telemetry and review survived restart of both MongoDB and FastAPI"
                    )
            finally:
                stop(api_proc)
                stop(mongo)
