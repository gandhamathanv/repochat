# 0004: LangGraph for control flow only (overrides "no LangChain" rule)
Date: 2026-12-11   Status: accepted
## Context
- CLAUDE.md default: plain Python, no LangChain/LlamaIndex (rule 6).
- Chat flow has branches: input guard may stop; follow-ups rewrite; retrieval may refuse without calling the LLM.
## Options
- A: Plain async function (+ least code, no new dep; − branching grows implicit, no graph picture)
- B: LangChain/LlamaIndex retrievers, vector stores, splitters (− hides retrieval/chunking, which is the core of this product)
- C: LangGraph `StateGraph` only for flow; nodes are our own code (+ explicit nodes/edges, exportable diagram, optional tracing; − extra dependency, brings langchain-core)
## Decision
- C. Graph: guard_input -> rewrite -> route_intent -> retrieve -> generate | refuse -> finalize (`docs/diagrams/chat-graph.mmd`). Selected via `CHAT_PIPELINE=langgraph`.
- No LangChain retrievers/vector stores/splitters; retrieval, chunking, prompts, Gemini client are plain Python.
- Token streaming goes out through a LangGraph custom stream writer.
- Optional LangSmith tracing, off by default (sends prompts incl. code snippets).
## Why / trade-off
- Explicit flow + diagram for the README.
- Pipeline is behind `ChatPipeline`, so a plain-Python implementation can replace it with one file + env var.
- `langgraph==1.3.2` pinned; transitive deps (langchain-core).
## Evidence
- none
## Prod path
- LangSmith/OpenTelemetry tracing; more nodes (rerank) added by config.
