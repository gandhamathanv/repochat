---
name: decision-log
description: Record key technical decisions as short ADRs. Use whenever a choice is made between alternatives (model, store, chunking, framework, UI approach) 
---

# Decision Log

## ADRs — `docs/decisions/NNNN-short-title.md`
Keep each under ~25 lines. Terse notes, not essays.
```markdown
# NNNN: <decision>
Date: YYYY-MM-DD   Status: accepted | superseded by NNNN
## Context
- what problem / constraint (must run locally, …)
## Options
- A: … (+ / −)
- B: … (+ / −)
## Decision
- chose X
## Why / trade-off
- …
## Evidence
- eval numbers or "none yet"
## Prod path
- what changes at scale
```
Expected ADRs: use-case choice, stack, LLM, embedding model, vector store, orchestration
(no framework), chunking, retrieval (k, threshold, hybrid?), prompt & context strategy,
guardrails, observability, testing/eval approach.

`docs/decisions/backlog.md` — "what I'd do with more time": one line per idea + why it was cut.
