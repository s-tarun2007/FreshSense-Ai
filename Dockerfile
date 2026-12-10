FROM node:22-bookworm-slim AS frontend
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend .
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng ca-certificates libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.8.0+cpu torchvision==0.23.0+cpu
COPY backend ./backend
COPY scripts/download_model.py ./scripts/download_model.py
RUN python scripts/download_model.py && chmod 0444 models/produce.pth && useradd -m -u 10001 freshsense
COPY --from=frontend /ui/dist ./frontend/dist
USER freshsense
RUN python -c "from backend.vision import load_model; load_model()"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=8s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=6)"
CMD ["python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8000"]
