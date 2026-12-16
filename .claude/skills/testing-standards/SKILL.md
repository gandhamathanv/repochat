---
name: testing-standards
description: How to write and run tests in this repo — layout, mocking the LLM, fixtures, what must be covered, and the verification commands. Use whenever adding or changing code, or before claiming any task is done.
---

# Testing Standards

## Layout
```
backend/tests/
  unit/          # pure logic, no network, fast (<5s total)
  integration/   # FastAPI TestClient + real local vector store in tmp dir, LLM faked
  evals/         # real model calls, opt-in, not in default pytest run
  conftest.py    # shared fixtures: fake_llm, fake_embedder, tmp_store, sample_docs
frontend/src/**/*.test.tsx
```
Mark evals with `@pytest.mark.eval` and exclude by default (`addopts = -m "not eval"`).

## Fakes, not mocks-everywhere
- `FakeLLM`: returns scripted responses; records prompts so tests can assert on assembly.
- `FakeEmbedder`: deterministic vectors (e.g. hash-based) so retrieval tests are stable.
- Inject via FastAPI dependency overrides — never monkeypatch the SDK module.

## Coverage priorities (in order)
1. Chunking (boundaries, overlap, metadata)
2. Retrieval (top-k, filters, threshold → refusal)
3. Prompt/context assembly (budget truncation, source delimiting)
4. Citation parsing & validation
5. API contract (status codes, error shapes, upload limits)
6. Frontend: chat renders streamed answer + citations; error state shows

## Style
- One behaviour per test; name `test_<unit>_<condition>_<expected>`.
- Arrange/Act/Assert; no logic in tests; no sleeps.
- Tests must be deterministic and run offline.

## Verification (paste output before claiming done)
```
cd backend && ruff check . && ruff format --check . && mypy app && pytest -q
cd frontend && npm run lint && npx tsc --noEmit && npm test -- --run
```
