# Image de l'API et du worker SAH-IA OCR (même image, commande différente)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    STORAGE_DIR=/data/storage

WORKDIR /app
COPY requirements.txt .
RUN grep -v '^pytest\|^httpx\|^#' requirements.txt > /tmp/req.txt && pip install -r /tmp/req.txt && rm /tmp/req.txt

COPY . .
RUN useradd --system --uid 10001 --home-dir /app sahia \
    && mkdir -p /data/storage /app/outbox \
    && chown -R sahia:sahia /data /app/outbox \
    && chmod +x /app/docker-entrypoint.sh

USER sahia
EXPOSE 8000
ENTRYPOINT ["/app/docker-entrypoint.sh"]
# --proxy-headers : l'adresse IP réelle vient de Nginx (le backend n'est pas exposé hors du réseau Docker)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)" || exit 1
