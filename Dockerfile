# Build the React dashboard separately. Node is not needed at runtime.
FROM node:24-bookworm-slim AS dashboard
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
WORKDIR /service
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 QUICKCOMM_FREE=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 MALLOC_ARENA_MAX=2
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-render.txt ./
RUN pip install --no-cache-dir -r requirements-render.txt

# Bake verified model files into the image instead of re-downloading on every wake.
COPY app/__init__.py app/embeddings.py app/
RUN python -c "from app.embeddings import download_files, MODEL, BASE, FILES; download_files(MODEL, BASE, FILES)"
COPY app/ app/
RUN python -c "from app.reranker import download_files, MODEL, BASE, FILES; download_files(MODEL, BASE, FILES)"
COPY evaluate.py preview_classifier.py precision_features.py relevance_features.py ./
COPY benchmarks/classifier.json benchmarks/precision_model.json benchmarks/
COPY --from=dashboard /ui/dist frontend/dist
USER 10001
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
