# 0003: Gemini free tier with a model pool, fallback, cooldown and balancers
Date: 2026-12-11   Status: accepted
## Context
- Anyone should be able to run it with a free key; free-tier limits are per model and per project, so 429s are expected.
- Original skeleton used Anthropic (removed).
## Options
- A: Single Anthropic model (+ simple; − paid key required)
- B: Single Gemini model (+ free; − 429 stops the app)
- C: Ordered pool of Gemini models behind one `LLMClient` with router + balancer (+ survives 429s; − more code, per-process state)
## Decision
- C. `LLM_MODELS` (answer) and `REWRITE_MODELS` (lighter models first) are JSON lists in config; ids are never in code. Defaults in `config.py`: gemini-3.6-flash, 3.8-flash, 3.5-flash-lite, 3.1-flash-lite.
- Router (`app/llm/router.py`): balancer picks an available model; on 429 the model cools down for `LLM_COOLDOWN_SECONDS` (60), or the provider retry delay if longer, daily quota until next Pacific midnight; no requests to a cooling model; then next model. Transient errors: `LLM_TRANSIENT_RETRIES` (1) then next model.
- Fallback only before the first streamed event; later failures end in an `error` event (same reasoning as ADR 0001).
- Balancers (`LLM_BALANCER`): `priority` (default), `round_robin`, `least_used`.
- All models busy -> `llm_rate_limited` with `retry_after`.
- Optional client-side budgets per model: `rpm`, `tpm`, `rpd`.
## Why / trade-off
- Free-tier survivability.
- Cooldown state is in memory (`MODEL_STATE_STORE=memory`), per process; a shared store is needed for several replicas (postgres store not implemented yet).
- Free tier: Google may use prompts on the unpaid tier (README h).
- `gemini-3.6-flash` answered live in the end-to-end run (2026-12-11); the other pool entries come from Google's model list (Dec 2026) and haven't been exercised. Free-tier RPM/TPM/RPD are per project and only visible in AI Studio, so `rpm/tpm/rpd` are left unset and 429 cooldowns do the work.
## Evidence
- none yet; eval `fallback_rate` metric will show how often the first model did not serve.
## Prod path
- paid tier / Vertex AI, shared state store, more providers via the `provider` field per pool entry.
