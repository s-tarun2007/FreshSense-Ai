# FreshSense AI

FreshSense is a produce-monitoring workspace for intake, visual inspection, sensor readings and stock rotation. The React interface uses a FastAPI backend, a trained CPU image classifier, Tesseract OCR and persistent MongoDB storage. New workspaces start empty.

## Run locally

Install Docker Desktop with Linux containers, Docker Compose v2 and Python 3. From the repository root:

```sh
python scripts/configure.py
docker compose up --build --wait
```

Open **http://localhost:8000** and choose **Create a workspace**. The first build downloads CPU PyTorch, the frontend dependencies and a checksum-verified 9 MB model. Subsequent scans run locally. Run `docker compose stop` to stop the app and `docker compose up -d` to start it again. MongoDB uses the named volume `mongo-data`. Keep the generated `.env` with the deployment and back up the database volume.

## Try the complete workflow

1. Choose **Add batch**. Enter a batch name, select **banana**, and enter a storage zone. Enter the package date or storage limit only when available. The optional barcode lookup uses Open Food Facts. The label reader returns recognized text for human transcription and confirmation.
2. Open the saved batch in **Inventory**, select **New observation**, and upload a photo of a single banana. For a repeatable software demonstration, the repository includes **frontend/public/banana.webp**, an explicitly identified reference photo.
3. Select **Analyse photo**. The result includes the persisted image, visual class, model output and inference time. Subsequent photos include the first observation and a colour-histogram comparison. Eligible zone readings appear alongside the image.
4. Open **Inspections** to see observations flagged by the model, a past printed date or a configured temperature limit. Record the actual inspection and action. Reopen **Observations** after refreshing or signing in again to recover the evidence.
5. **Inventory** orders batches by earliest printed date. **Devices** registers a node and shows the last 100 samples. The overview and device readings update every 15 seconds. The observations view pages through the full history.

## Sensor protocol

Register a device under the same zone name as the batch. FreshSense displays its token once. A device sends `POST /api/telemetry` with `Authorization: Bearer <device token>` and JSON. Generate one UUID per measurement and reuse it when retrying. Synchronize the device clock. At least one channel is required. This example shows the data shape. Supply actual measurements and a current ISO timestamp.

```json
{
  "event_id": "30a605a0-c592-41e6-a44d-73c150692df2",
  "measured": "2026-12-10T12:00:00Z",
  "temp_c": 12.4,
  "humidity_pct": 68.5,
  "gas_ohm": 24510,
  "mq135_adc": 384
}
```

The server binds each device to its registered owner and zone. Revoking its token leaves previous readings intact. Each scan snapshots the latest sample from that zone within the preceding 15 minutes. BME688 gas resistance and MQ-135 raw ADC values remain in their original units. They describe shared zone conditions. Physical calibration and attribution to a specific item require additional experiments.

## Architecture and operations

- **Frontend** uses React, TypeScript, Tailwind CSS and Vite. FastAPI serves the compiled application and same-origin APIs. The Vite development proxy forwards `/api` to port 8000.
- **Backend and data** use MongoDB collections for accounts, expiring opaque sessions, batches, observations, readings, devices, cached product lookups and sign-in throttling. Each observation saves its JPEG, model version, evidence and inspection record together. Owner-scoped reads isolate workspaces. Intake, scan and device-event IDs support retries.
- **Inference** follows the published MobileNetV2 preprocessing and class ordering for apple, banana, bitter gourd, capsicum, orange and tomato. Select the actual produce type at intake. Other products support inventory and photo evidence with classification disabled. A model score describes the classifier output. Field accuracy, food safety and remaining shelf life require independent validation. Colour-distance values reflect image and lighting changes.
- **Catalogue** requests the Open Food Facts v2 product endpoint using a project user agent. Successful responses are cached for one day. Missing barcodes and upstream outages leave manual intake available. Product data attribution: Open Food Facts contributors, Open Database License.
- **Public hosting** requires a host with persistent disk, HTTPS and sufficient RAM for CPU PyTorch. The Compose configuration binds port 8000 to loopback for use behind a TLS reverse proxy. Set `PUBLIC_URL` to the HTTPS origin, set `COOKIE_SECURE=1` and keep `SESSION_SECRET` stable. MongoDB is on an internal network with an application-scoped account. Limit request bodies to 6 MB at the proxy. The deployment timezone defaults to Asia/Kolkata and can be changed with `WORKSPACE_TIMEZONE`.
- **Google sign-in** uses OpenID Connect. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` together with `PUBLIC_URL` and `SESSION_SECRET`. In Google Cloud, register the exact redirect URI `<PUBLIC_URL>/api/auth/callback` and restart the app. OAuth accounts are separate from local password accounts. Email/password sign-in works without provider credentials.
- **API reference** is served at `/docs`. Readiness is available at `/api/health`. A missing checkpoint or catalogue outage returns an actionable error.

## Vercel deployment

Use the repository root of the branch containing the application. The Container preset in `vercel.json` builds the same Dockerfile used by the integration tests, including React, FastAPI, Tesseract and the pinned image classifier. It routes requests to port 8000 and enables secure session cookies.

Connect a persistent MongoDB database to the production environment. The application accepts the Atlas integration variable `MONGODB_URI` or an explicit `MONGO_URI`. The database name is `freshsense` by default and can be set with `MONGO_DB`. For Google sign-in, configure the provider and canonical HTTPS origin as described above.

After the project is linked and database access is configured, deploy the application branch with `vercel deploy --prod`. On the resulting production domain, check `/api/health`, create a workspace, add a batch, upload the reference photo and reopen the observation after reloading.

## Development and verification

Use Python 3.12, MongoDB 7, Tesseract with English language data, Node.js 22 and npm. In an activated Python environment:

```sh
python -m pip install -r requirements.txt
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0+cpu torchvision==0.23.0+cpu
python scripts/download_model.py
cd frontend
npm ci
npm run build
cd ..
python -m uvicorn backend.main:app --port 8000
```

The default server connects to a MongoDB instance at `mongodb://127.0.0.1:27017`. For managed MongoDB set `MONGO_URI` and `MONGO_DB`; credentials may be supplied in the URI or via `MONGO_USER` and `MONGO_PASSWORD`. For frontend development run `npm run dev` in `frontend` with the API running.

The scripts below add private test accounts and records. Use an isolated test deployment. Set `BASE_URL` to the running server; its default for tests is `http://127.0.0.1:8787`. Browser checks need the Python Playwright package and Chromium (`python -m playwright install chromium`). `CHROMIUM_PATH` is an optional executable override.

```sh
python tests/verify.py
python tests/browser_flow.py
```

`python tests/persistence.py` creates an isolated, temporary MongoDB directory and starts the API. It runs the HTTP checks, restarts both processes and compares the stored evidence. Set `MONGOD` if the executable is outside PATH and use an available local API port. See [the implementation checklist](IMPLEMENTATION.md) for executed checks and open dependencies.

## Sources

- [MobileNetV2 produce classifier, Piyu12, Apache-2.0](https://huggingface.co/Piyu12/fruit-veg-freshness-mobilenetv2/tree/10b117bb88ec0f96c8e02947854fbd8a6626ec39). The download script pins the revision and validates SHA-256 before installation. Weights are fetched from the author.
- [Banana-Single by Evan-Amos, Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Banana-Single.jpg). The reference asset is resized and converted to WebP. Both the original photo and this derivative are [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
- [Open Food Facts product API](https://openfoodfacts.github.io/documentation/docs/Product-Opener/v2/products/get-product-by-code/).
