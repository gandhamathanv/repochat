# Deployment notes


- Run: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`, open http://localhost:8080.
- Needs `backend/.env` with `GEMINI_API_KEY` (`/ready` reports `llm_key: false` without it).
- Ports: only the frontend is published (`8080`, override with `FRONTEND_PORT`). Backend and db are internal-only.
- nginx (`nginxinc/nginx-unprivileged`, uid 101, port 8080) serves the SPA and proxies `/api/` to `backend:8000`: same origin, no CORS needed. `CORS_ORIGINS` is still set to `http://localhost:8080`.
- SSE: `proxy_buffering off`, `proxy_read_timeout 300s`; upload limit `client_max_body_size 55m` (repo cap is 50 MB).
- Backend image: multi-stage (uv builder, `python:3.12-slim` runtime + git), non-root uid 10001, tree-sitter grammars and the jina embedding model baked in (no download at startup).
- Single uvicorn worker on purpose: ingest jobs run in-process and LLM model state is in memory.
- Prod override drops the dev bind mounts and the `model_cache` volume; `pgdata` and `repos_data` persist. `down -v` wipes them.
- `VITE_CONTEXT_WINDOW` is a build arg (baked into the bundle): `VITE_CONTEXT_WINDOW=200000 docker compose ... build`.
- Image sizes (disk usage / content size): backend 1.92 GB / 597 MB, frontend 83.2 MB / 23.5 MB.
- Verified: both images build, `/` and SPA routes 200, `/api/repos` through nginx 200, assets gzip + immutable cache, `index.html` no-cache, `/ready` all checks true (with a key set).
- Dev `.dockerignore` now excludes `tests` and `Dockerfile*` from the build context (tests are bind-mounted in dev anyway).
- Prod gaps: db credentials are the dev defaults, no TLS (put a TLS proxy/LB in front), no auth.
