FROM python:3.12-slim AS api
WORKDIR /srv
ENV PYTHONPATH=/srv/backend:/srv PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends nginx ca-certificates && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt /srv/backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY alembic.ini .
COPY scripts scripts
COPY seed seed
COPY simulator simulator
COPY tests/live.py tests/live.py
COPY nginx nginx
RUN useradd --create-home mesh
USER mesh
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]

FROM node:22-bookworm-slim AS storefront
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN VITE_API_URL= npm run build

FROM api AS render
COPY --from=storefront /web/dist /srv/public
EXPOSE 10000
CMD ["bash","scripts/start-render.sh"]
