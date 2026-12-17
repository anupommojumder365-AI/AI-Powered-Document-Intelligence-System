FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DOC_MODEL_CACHE=/opt/models HF_HOME=/opt/models DOC_DATA_DIR=/data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgomp1 && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home app && mkdir /data /opt/models && chown -R app:app /data /opt/models
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=app:app engine ./engine
USER app
RUN DOC_EMBED_OFFLINE=0 python -c "from engine.semantic import encoder; print(len(next(encoder().embed(['invoice']))))"
ENV HF_HUB_OFFLINE=1 DOC_EMBED_OFFLINE=1
CMD ["python","-m","uvicorn","engine.api:app","--host","0.0.0.0","--port","8783"]
