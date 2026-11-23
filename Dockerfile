# Donation Reconciliation Assistant - one container: API + web app + scheduler.
# Build:  docker build -t wateraid-recon .
# Run:    docker run -p 8000:8000 -v recon-data:/app/data wateraid-recon
FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package*.json frontend/.npmrc ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000 RECON_LOG_FILE=
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt "psycopg[binary]>=3.1"
COPY backend/ backend/
COPY data/sample/ data/sample/
COPY data/demo_days/ data/demo_days/
COPY data/learn/ data/learn/
COPY data/learn_rules/ data/learn_rules/
COPY --from=web /web/dist frontend/dist
RUN useradd -m recon && mkdir -p data && chown -R recon /app
USER recon
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["sh", "-c", "uvicorn backend.app.main:app --host $HOST --port $PORT --proxy-headers"]
