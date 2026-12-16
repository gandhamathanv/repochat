---
name: containerize
description: Docker and docker-compose conventions for running the whole app with one command, plus notes for the cloud-deployment README section. Use when creating/changing Dockerfiles, compose, env setup, or writing the productionization notes.
---

# Containerization

## Goal
A new user runs: `cp .env.example .env` → add API key → `docker compose up --build` → open the UI.
Nothing else.

## Backend Dockerfile
- `python:3.12-slim`, multi-stage (deps layer cached separately from source).
- Non-root user; `WORKDIR /app`; no secrets in image; `.dockerignore` excludes `.env`, data, venvs, tests results.
- `uvicorn app.main:app --host 0.0.0.0 --port 8000`; `HEALTHCHECK` hitting `/health`.

## Frontend Dockerfile
- Build with `node:<lts>-alpine`, serve static build with a minimal server (nginx alpine),
  proxy `/api` to backend so there is no CORS in the compose setup.

## docker-compose.yml
- Services: `backend`, `frontend` (and `vectordb` only if not embedded).
- Named volume for vector store + uploads so data survives restarts.
- `env_file: .env`; `depends_on` with `condition: service_healthy`.

## Productionization notes
- Compute: containers on ECS Fargate / Cloud Run / Azure Container Apps.
- Vector store: managed pgvector (RDS/Cloud SQL/Azure PG) or a managed vector DB.
- Uploads: object storage (S3/GCS/Blob) + async ingestion via queue (SQS/PubSub) + worker.
- Secrets: Secrets Manager / Secret Manager / Key Vault. Auth: OIDC + per-tenant isolation.
- Observability: OTel → CloudWatch/Cloud Trace/App Insights; LLM traces (e.g. Langfuse) if needed.
- Scale: stateless API behind LB, autoscale on latency; cache embeddings/answers; rate limits per user.
- CI/CD: lint/test/eval gate → build image → deploy via IaC (Terraform).
