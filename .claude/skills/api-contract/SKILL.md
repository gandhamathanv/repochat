---
name: api-contract
description: REST/streaming API conventions shared by backend and frontend — endpoint shapes, Pydantic schemas, error format, SSE streaming events, upload handling. Use when adding or changing an endpoint or the frontend API client.
---

# API Contract

## Endpoints (baseline — adapt names to the chosen option)
| Method | Path | Purpose |
|---|---|---|
| POST | `/api/documents` | multipart upload → ingest; returns `{doc_id, name, chunks, status}` |
| GET | `/api/documents` | list ingested docs |
| DELETE | `/api/documents/{doc_id}` | remove doc + its vectors |
| POST | `/api/chat` | `{conversation_id?, message, filters?}` → SSE stream |
| POST | `/api/feedback` | `{request_id, rating, comment?}` (optional) |
| GET | `/health`, `/ready` | probes |

Version under `/api` only; no `/v1` needed for this scope (note it as a prod step).

## Schemas
- Every request/response is a Pydantic model in `app/schemas/`; FastAPI `response_model` set.
- Frontend mirrors them in `src/types/api.ts`. Field names: snake_case on the wire.

## Error format (all non-2xx)
```json
{"error": {"code": "UPLOAD_TOO_LARGE", "message": "user-safe text", "request_id": "..."}}
```
One exception handler maps app errors → status + code. No stack traces to clients.

## Chat streaming (SSE)
Events, in order:
- `event: meta` → `{request_id, conversation_id}`
- `event: token` → `{text}` (many)
- `event: citations` → `{citations: [{id, doc_name, location, snippet}]}`
- `event: done` → `{refused, usage}`
- `event: error` → error object (then close)
The frontend must handle each event and an abrupt close.

## Rules
- Validate at the edge; services receive typed models.
- Uploads: size/type limits from config; respond 413/415 with the error format.
- CORS restricted to the frontend origin from config.
- Idempotency: re-uploading identical content returns the existing doc_id.
