# ---------- Fase 1: compila il sito React (Vite) ----------
FROM node:20-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---------- Fase 2: API FastAPI che serve anche il sito compilato ----------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
# Script di manutenzione da lanciare via SSH (es. python scripts/reset_password.py)
COPY backend/scripts ./scripts
COPY --from=frontend /build/dist /app/frontend/dist
ENV FRONTEND_DIST=/app/frontend/dist
# Railway (e Fly.io) passano la porta nella variabile PORT
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
