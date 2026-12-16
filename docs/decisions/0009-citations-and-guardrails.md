# 0009: Citations, untrusted sources, and guardrails
Date: 2026-12-11   Status: accepted
## Context
- Answers must cite sources or say "I don't know"; repo content is untrusted (may contain prompt injection or secrets); users supply URLs/zips.
## Options (citations)
- A: Strip invalid `[n]` server-side before streaming (− needs buffering, kills streaming latency)
- B: Stream as-is; run `citation_check` on the finished answer (log invalid markers); client renders only `[n]` that exist in `sources` (+ keeps streaming; − invalid marker briefly visible as text)
## Decision
- B. See `docs/api-contract.md` (citation rule) and commit `425e010`.
- Sources are sent first (`sources` event), numbered 1..k, with snippet, line range and commit-pinned GitHub URL (GitHub repos only).
- Prompt v1: cite with `[n]`, one marker per source, never invent files; source blocks are `<source n path lines>` delimited and declared untrusted; exact refusal text when sources do not contain the answer.
- No relevant sources -> refusal without an LLM call (`done.refused=true`).
- Input guards: `length` (messages/chars caps), `injection_hint` flags likely injection phrasing but does not block (regex block = false positives + bypassable; defence is structural).
- Secret masking (`SECRET_MASKER=regex`) before embedding or sending to the LLM: AWS/GitHub/Google/Slack tokens, private keys, quoted `password/secret/token/api_key = "..."` literals; line counts preserved so citations stay accurate. `.env*` files skipped.
- Ingest safety: only `https://github.com/<owner>/<repo>`, `git clone --depth 1`, timeout `CLONE_TIMEOUT_SECONDS`, hooks disabled, symlinks off, no submodules; zip: zip-slip, symlink, encrypted entries, size/file-count caps.
## Why / trade-off
- Regex masking misses secrets without a recognisable shape.
- Injection defence is structural, not guaranteed.
- No output-side PII or toxicity filter.
## Evidence
- `citation_validity`, `citation_rate`, `refusal_accuracy`, `fabricated_path_rate` in evals; prompt-injection cases are unit tests only (not in golden set).
## Prod path
- stronger secret scanning, per-user rate limits, LLM-judge groundedness check.
