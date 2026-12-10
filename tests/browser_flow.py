"""Exercise the built React app in Chromium against a live HTTP server and MongoDB."""

import io
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import httpx
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = os.getenv("BASE_URL", "http://127.0.0.1:8787")
email = f"browser-{uuid4()}@example.test"
password = "workflow-" + str(uuid4())
with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.getenv("CHROMIUM_PATH") or None,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(viewport={"width": 1320, "height": 900})
    crashes = []
    page.on("pageerror", lambda exc: crashes.append(str(exc)))
    page.goto(BASE)
    page.get_by_role("button", name="Create a workspace").click()
    page.get_by_label("Email", exact=True).fill(email)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Create workspace", exact=True).click()
    expect(page.get_by_role("heading", name="Storage overview")).to_be_visible()
    page.get_by_role("button", name="Add batch").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_text("Read a barcode or package label").click()
    dialog.get_by_label("Barcode number").fill("3017620422003")
    dialog.get_by_role("button", name="Look up").click()
    # Upstream availability is tracked separately. Manual intake remains available.
    page.wait_for_function(
        """() => !document.querySelector('dialog button[type=button]:disabled')""",
        timeout=20000,
    )
    label = Image.new("RGB", (700, 120), "white")
    ImageDraw.Draw(label).text(
        (15, 20), "LOT 142 BANANA", font=ImageFont.load_default(size=50), fill="black"
    )
    buf = io.BytesIO()
    label.save(buf, "PNG")
    dialog.get_by_label("Label photo for OCR").set_input_files(
        {"name": "label.png", "mimeType": "image/png", "buffer": buf.getvalue()}
    )
    expect(dialog.locator("pre")).to_contain_text("142")
    dialog.get_by_label("Barcode number").fill("")
    dialog.get_by_label("Batch name").fill("Banana delivery")
    dialog.get_by_label("Produce type").select_option("banana")
    dialog.get_by_label("Storage zone").fill("Bay A")
    dialog.get_by_label("Printed date").fill("2024-01-01")
    dialog.get_by_label("Lot reference").fill("142")
    dialog.get_by_label("Upper storage limit").fill("15")
    dialog.get_by_role("button", name="Save batch").click()
    expect(page.get_by_text("Banana delivery", exact=True)).to_be_visible()
    page.get_by_role("button", name="Devices", exact=True).click()
    page.get_by_role("button", name="Register device", exact=True).click()
    dialog.get_by_label("Device name").fill("Test node")
    dialog.get_by_label("Storage zone").fill("Bay A")
    dialog.get_by_role("button", name="Register device").click()
    token = dialog.get_by_label("Device token").input_value()
    with httpx.Client(trust_env=False) as device:
        sent = device.post(
            BASE + "/api/telemetry",
            headers={"Authorization": "Bearer " + token},
            json={
                "event_id": str(uuid4()),
                "measured": datetime.now(timezone.utc).isoformat(),
                "temp_c": 18.2,
                "humidity_pct": 66,
            },
        )
        sent.raise_for_status()
    dialog.get_by_label("Close").click()
    expect(page.get_by_role("cell", name="18.2")).to_be_visible(timeout=20000)
    page.get_by_role("button", name="Inventory", exact=True).click()
    page.get_by_role("button", name="Banana delivery").click()
    dialog.get_by_role("button", name="New observation").click()
    dialog.get_by_label("Produce photo").set_input_files(
        ROOT / "frontend/public/banana.webp"
    )
    dialog.get_by_role("button", name="Analyse photo").click()
    expect(dialog.get_by_text("Observation evidence")).to_be_visible(timeout=45000)
    expect(dialog.get_by_text("MobileNetV2", exact=False)).to_be_visible()
    expect(dialog.get_by_text("Zone temperature exceeds", exact=False)).to_be_visible()
    assert dialog.locator("img").evaluate("i=>i.complete && i.naturalWidth > 0")
    dialog.get_by_label("Close").click()
    page.get_by_role("button", name="Inspections").click()
    page.get_by_role("button", name="Banana delivery").click()
    dialog.get_by_label("Inspection note").fill("Checked by receiving team")
    dialog.get_by_role("button", name="Save inspection note").click()
    expect(dialog.get_by_text("Checked by receiving team")).to_be_visible()
    dialog.get_by_label("Close").click()
    expect(page.get_by_text("No open inspections")).to_be_visible()
    page.reload()
    page.get_by_role("button", name="Observations", exact=True).click()
    page.get_by_role("button", name="Banana delivery").click()
    expect(dialog.get_by_text("Checked by receiving team")).to_be_visible()
    dialog.get_by_label("Close").click()
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="Overview", exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Workspace sign-in")).to_be_visible()
    assert not crashes, crashes
    print(
        "PASS Chromium: registration, OCR, intake, sensor provisioning and live update, upload, inference, image, inspection, refresh, mobile layout and sign-out"
    )
    browser.close()
