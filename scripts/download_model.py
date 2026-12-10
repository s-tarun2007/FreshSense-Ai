"""Fetch the exact upstream checkpoint. The application also verifies it on load."""

import hashlib
import os
from pathlib import Path
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
REVISION = "10b117bb88ec0f96c8e02947854fbd8a6626ec39"
SHA256 = "10ddb94422bb09dec7eef3559508b8c3bcb3db45441cf72b16988b73cbb78d84"
URL = f"https://huggingface.co/Piyu12/fruit-veg-freshness-mobilenetv2/resolve/{REVISION}/freshness_mobilenetv2_state_dict.pth"
PATH = ROOT / "models" / "produce.pth"


def download():
    PATH.parent.mkdir(exist_ok=True)
    if PATH.exists() and hashlib.sha256(PATH.read_bytes()).hexdigest() == SHA256:
        return
    with tempfile.NamedTemporaryFile(dir=PATH.parent, delete=False) as temp:
        tmp = Path(temp.name)
    try:
        with urllib.request.urlopen(URL, timeout=90) as response:
            tmp.write_bytes(response.read(12_000_000))
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != SHA256:
            raise RuntimeError("Checkpoint checksum mismatch")
        os.replace(tmp, PATH)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    download()
    print("Verified MobileNetV2 checkpoint")
