# 0001 — Chat streaming contract (SSE)


## Context
- Chat answers take seconds; users should see tokens as they arrive.
- Frontend (React) and backend (FastAPI) are separate processes; browser talks to `POST /api/chat`.
- Need to surface mid-stream LLM failures without a broken connection.

## Options considered
- **Non-streaming JSON**: simplest, easy to test; long perceived latency, no partial output.
- **WebSockets**: bidirectional; more infra (connection state, proxies, auth), not needed since the client only sends one request per turn.
- **SSE over POST (chosen)**: one-way server push over plain HTTP; works with `fetch` + stream reader, proxies, and TestClient.

## Choice
SSE frames over `POST /api/chat`: `token` (`{"text"}`), then `done` (`{}`), or `error` (`{"code","message"}`).
Validation failures happen before streaming and return a normal 422 JSON.

## Trade-offs
- Native `EventSource` is GET-only, so the frontend must parse the stream from `fetch` itself.
- Once streaming starts, HTTP status is already 200; failures must be signalled in-band via the `error` event.
- SDK retries only cover connection setup; a mid-stream failure is not retried (would duplicate tokens).
- No resume/`Last-Event-ID` support; a dropped connection means re-asking.
- Error codes are a small stable set (`llm_timeout`, `llm_rate_limited`, `llm_unavailable`, `llm_bad_request`, `llm_error`, `internal_error`) so the UI can branch without parsing messages.
