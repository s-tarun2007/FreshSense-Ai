# Implementation and verification

Executed on 10 December 2026 with Python 3.12, FastAPI, a real MongoDB 7.0.20 process, CPU PyTorch 2.8, Tesseract and headless Chromium. The browser loaded the built React bundle and called the real API on the same origin. Test records were confined to disposable databases. The test photo is a reference banana photograph. Sensor inputs in verification were explicitly provided test measurements.

| Module | Status | Executed verification |
|---|---|---|
| React workspace | Verified locally | TypeScript and Vite production build passed. Chromium registered a user, navigated inventory and observations, reviewed evidence, signed out and checked the layout at 390 px. |
| Account isolation and sessions | Verified locally | Registered two users. Signed out, rejected an expired session after logout, signed back in and denied cross-account scan and image access. Session survived application and database restart. |
| Barcode and OCR intake | Verified locally | The live Open Food Facts API returned Nutella for 3017620422003. A separate upstream outage returned a recoverable error. Tesseract recovered a known lot number from an uploaded image. Browser test confirmed label text before intake. |
| Batch register and stock rotation | Verified locally | Created dated and undated batches, checked FEFO ordering, replayed an intake and rejected a conflicting request ID. Browser created and reopened a batch. |
| Image inference and evidence | Verified locally | Uploaded a real banana image to a supported batch, ran the checksum-pinned MobileNetV2, saved the model output and decoded the stored JPEG. A corrupt upload was rejected. Unsupported produce retained evidence with classification disabled. A subsequent photo linked to the first observation for visual comparison. |
| Device ingestion | Verified software path | Issued a zone-scoped device token through the browser, sent a timestamped HTTP reading, validated its channels, checked duplicate-event handling, and rejected a revoked token. The dashboard displayed the new reading after polling. Physical sensors remain untested. |
| Inspection and history | Verified locally | A scan attached a recent same-zone reading. A past printed date and a configured temperature excursion created inspection reasons. The Chromium client saved a note, observed the queue clear and reopened the result after reload. The API test checked queue and observation totals. |
| MongoDB persistence | Verified locally | Stopped both MongoDB and FastAPI, restarted both on the same data directory, recovered session, batch, inference, sensor reading and inspection note, and compared photo bytes. |
| Docker deployment | Configuration implemented | Multi-stage image, CPU weights download, authenticated MongoDB initialization, health checks, persistent volume and a Compose/browser verification workflow are included. Compose configuration validation passed. The initial clean-runner build exposed a root-only checkpoint. The image now makes the checkpoint readable and loads it during build as the unprivileged application user. The PR workflow exercises the packaged API and browser. |
| Google sign-in | Implemented, live verification pending | OIDC routes and configuration are present. Email/password login was exercised. A real Google client ID, client secret and registered callback are needed for the external sign-in test. |
| Field evaluation | Pending | Independent, batch-separated labels and calibrated hardware are needed to measure real-world errors or validate quality-life predictions. The deployed inference architecture uses an upstream visual classifier and explicit inspection rules. |

## Repeat the checks

The HTTP suite is in `tests/verify.py`. The browser suite is in `tests/browser_flow.py`. The restart suite is in `tests/persistence.py`. The [README](README.md) lists commands, environment variables and the first scan workflow.

No public application URL or hardware trial has been verified. The reference-image result demonstrates software execution. It provides no population-level accuracy estimate.
