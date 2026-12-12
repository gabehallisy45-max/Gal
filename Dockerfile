# syntax=docker/dockerfile:1
FROM node:22-bookworm-slim AS frontend
WORKDIR /build/web
COPY web/ ./
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca; fi; \
    npm ci --no-audit --no-fund && npm run build && rm -rf node_modules /root/.npm

FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080 STOCKFISH_PATH=/usr/games/stockfish
WORKDIR /srv/gal
RUN apt-get update \
    && apt-get install -y --no-install-recommends stockfish ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r gal \
    && useradd --no-log-init -r -g gal gal
COPY requirements.txt requirements-web.txt ./
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi; \
    python -m pip install --no-cache-dir -r requirements-web.txt
RUN --mount=type=bind,source=ace,target=/source-engine \
    --mount=type=bind,source=gal_web,target=/source-web \
    --mount=type=bind,from=frontend,source=/build/web/dist,target=/source-dist \
    cp -R /source-engine ./ace && cp -R /source-web ./gal_web \
    && mkdir -p web && cp -R /source-dist ./web/dist \
    && chmod -R a+rX /srv/gal
USER gal
EXPOSE 8080
HEALTHCHECK --interval=25s --timeout=4s --start-period=15s --retries=3 \
    CMD python -c "from urllib.request import urlopen; import os; urlopen('http://127.0.0.1:'+os.environ['PORT']+'/api/health', timeout=3).close()"
CMD ["sh", "-c", "exec python -m uvicorn gal_web.server:app --host 0.0.0.0 --port \"${PORT:-8080}\" --workers 1 --limit-concurrency 64 --timeout-keep-alive 5 --timeout-graceful-shutdown 4 --no-server-header"]
