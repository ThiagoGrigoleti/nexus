FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci
COPY dashboard/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng fonts-liberation     && rm -rf /var/lib/apt/lists/*     && useradd --uid 10001 --create-home nexus     && install -d -o nexus -g nexus /data
WORKDIR /app
COPY pyproject.toml ./
COPY nexus/ ./nexus/
COPY configs/ ./configs/
RUN pip install --no-cache-dir .
COPY --from=frontend /build/dist ./dashboard/dist
ENV PYTHONUNBUFFERED=1 NEXUS_DATA=/data
USER nexus

