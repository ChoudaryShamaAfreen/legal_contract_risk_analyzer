FROM node:22-slim AS frontend
WORKDIR /build
RUN corepack enable && corepack prepare pnpm@11.25.0 --activate
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ .
RUN pnpm build

FROM python:3.12-slim
ARG INSTALL_ML=0
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt requirements-ml.txt ./
RUN if [ "$INSTALL_ML" = "1" ]; then pip install --no-cache-dir -r requirements-ml.txt; \
    else pip install --no-cache-dir -r requirements.txt; fi \
    && useradd --create-home contractguard
COPY backend backend
COPY scripts scripts
COPY knowledge_base knowledge_base
COPY sample_contracts sample_contracts
COPY data/manifests data/manifests
COPY data/processed/sfcrd.jsonl data/processed/sfcrd.jsonl
COPY data/processed/nda-category-test.jsonl data/processed/nda-category-test.jsonl
COPY data/public_datasets/contract_nli/release.zip data/public_datasets/contract_nli/release.zip
COPY data/synthetic data/synthetic
COPY data/evaluation data/evaluation
COPY data/templates data/templates
COPY reports reports
COPY --from=frontend /build/dist frontend/dist
RUN mkdir vector_store && chown contractguard:contractguard vector_store
USER contractguard
EXPOSE 8000
CMD ["sh", "-c", "python -m scripts.import_datasets_to_mongodb && exec uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
