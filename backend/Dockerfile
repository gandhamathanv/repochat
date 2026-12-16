# Production image: deps built in a separate stage, model + grammars baked in so the container
# needs no network at startup (except for the LLM API and git clones).
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/venv UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
COPY migrations ./migrations
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin app \
    && mkdir -p /data/repos /models \
    && chown -R app:app /data/repos /models
ENV PATH=/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    MODEL_CACHE_DIR=/models \
    REPOS_DIR=/data/repos
WORKDIR /app
COPY --from=builder /venv /venv
COPY --from=builder --chown=app:app /app/app ./app
COPY --from=builder --chown=app:app /app/migrations ./migrations
USER app
# Grammars are cached under the runtime user's home (~/.cache), so download them as that user.
RUN python -c "import tree_sitter_language_pack as p; [p.get_language(l) for l in ('python','javascript','typescript','tsx','go','java')]"
# Bake the embedding model (~640 MB; fastembed lists 0.64 GB) into the image: no first-request
# download. The runtime EMBEDDING_MODEL must match the baked one.
ARG EMBEDDING_MODEL=jinaai/jina-embeddings-v2-base-code
ENV EMBEDDING_MODEL=${EMBEDDING_MODEL}
RUN python -c "import os; from fastembed import TextEmbedding; TextEmbedding(os.environ['EMBEDDING_MODEL'], cache_dir='/models')"
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)"]
# One worker on purpose: ingest jobs run in-process and LLM model state is in memory,
# so extra workers would not share either.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
