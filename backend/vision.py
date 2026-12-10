import hashlib
import io
import subprocess
import threading
import time
from functools import lru_cache

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

from scripts.download_model import PATH, REVISION, SHA256

CROPS = ("apple", "banana", "bitter gourd", "capsicum", "orange", "tomato")
MAX_BYTES = 5 * 1024 * 1024
model_lock = threading.Lock()


def decode(raw):
    if not raw or len(raw) > MAX_BYTES:
        raise HTTPException(413, "Choose an image smaller than 5 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if (
                image.format not in ("JPEG", "PNG", "WEBP")
                or image.width * image.height > 12_000_000
            ):
                raise HTTPException(422, "Use JPEG, PNG or WebP up to 12 megapixels.")
            return ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "The uploaded photo could not be decoded.")


@lru_cache(maxsize=1)
def load_model():
    if not PATH.exists() or hashlib.sha256(PATH.read_bytes()).hexdigest() != SHA256:
        raise RuntimeError("Verified weights unavailable")
    import torch
    from torchvision import models, transforms

    torch.set_num_threads(2)
    net = models.mobilenet_v2(weights=None)
    net.classifier = torch.nn.Sequential(
        torch.nn.Dropout(0.3), torch.nn.Linear(net.last_channel, 2)
    )
    net.load_state_dict(torch.load(PATH, map_location="cpu", weights_only=True))
    prep = transforms.Compose(
        [
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )
    return net.eval(), prep


def classify(image, crop):
    if crop not in CROPS:
        return {"status": "unsupported", "label": None}
    with model_lock:
        try:
            import torch

            model, prep = load_model()
        except (ImportError, RuntimeError, OSError) as exc:
            raise HTTPException(
                503,
                "Vision engine requires the verified MobileNetV2 checkpoint and CPU runtime.",
            ) from exc
        start = time.perf_counter()
        with torch.inference_mode():
            probs = model(prep(image).unsqueeze(0)).softmax(1)[0]
        idx = int(probs.argmax())
    return {
        "status": "inferred",
        "label": ["fresh-looking", "stale-looking"][idx],
        "model_score": round(float(probs[idx]), 4),
        "model": "MobileNetV2",
        "revision": REVISION,
        "latency_ms": round((time.perf_counter() - start) * 1000),
    }


def jpeg(image):
    out = io.BytesIO()
    image.thumbnail((960, 960))
    image.save(out, format="JPEG", quality=82)
    return out.getvalue()


def label_text(image):
    try:
        process = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"],
            input=jpeg(image),
            capture_output=True,
            check=True,
            timeout=12,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(
            503, "Label reader unavailable. Enter the package details manually."
        ) from exc
    return process.stdout.decode("utf-8", "replace").strip()[:3500]


def colour_distance(image, baseline_jpeg):
    """Total variation distance of per-channel intensity histograms, averaged over RGB."""

    def histogram(source):
        return source.resize((128, 128)).histogram()

    with Image.open(io.BytesIO(baseline_jpeg)) as baseline:
        ref = histogram(baseline)
    current = histogram(image)
    return round(sum(abs(a - b) for a, b in zip(ref, current)) / (2 * 3 * 128**2), 4)
