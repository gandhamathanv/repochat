---
name: rag-pipeline
description: Standards for building the RAG pipeline in this repo — ingestion, chunking, embeddings, vector store, retrieval, prompt assembly, context budgeting and citations. Use whenever creating or changing any of backend/app/ingestion, retrieval, or generation.
---

# RAG Pipeline Standards

## Pipeline shape (keep every stage a separate, testable unit)
```
load → parse → chunk → embed → store          (ingestion, offline per upload)
query → (rewrite) → embed → retrieve → (rerank) → assemble context → generate → cite → guard
```
Each stage is a function/class with a typed input and output. Stages talk via Pydantic models,
never raw dicts.

## Core models
```python
class Chunk(BaseModel):
    id: str               # stable: f"{doc_id}:{index}" or content hash
    doc_id: str
    text: str
    metadata: dict[str, str | int | float]  # source name, page/section/speaker/timestamp/path:line
class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float
class Answer(BaseModel):
    text: str
    citations: list[Citation]   # must reference RetrievedChunk ids actually passed to the LLM
    refused: bool
```

## Chunking — pick per domain, record in an ADR
| Option | Natural unit | Keep in metadata |
|---|---|---|
| Docs | heading/section, then ~500–800 tokens, 10–15% overlap | file, page, heading |
| Code | function/class/module (AST-aware where cheap), else file windows | path, symbol, line range, language |
| Meetings | speaker turns grouped into time windows (~1–3 min) | speakers, start/end timestamp, meeting id |
| Career | resume & JD sections (skills, experience, requirements) | doc type (resume/jd), job id, section |
Rules: never split mid-sentence; chunk size/overlap come from config; chunking is deterministic
and unit-tested.

## Embeddings & store
- Behind interfaces: `Embedder.embed(texts) -> list[list[float]]`, `VectorStore.upsert/query/delete`.
- Batch embedding calls; cache by content hash so re-ingest is idempotent.
- Store the embedding model name with the index; refuse to query an index built with another model.

## Retrieval
- Start with dense top-k (k from config, default ~5–8). Add metadata filters (doc, job id,
  meeting) when the question scopes to one.
- Hybrid (BM25 + dense) or a reranker only if evals show a gain — record the numbers in the ADR.
- Apply a minimum similarity threshold; below it, take the refusal path.

## Context assembly
- Explicit token budget: `system + history + chunks + answer_reserve <= model_limit`.
- Conversation history: keep last N turns; summarise older ones only if needed.
- For follow-ups, rewrite the question into a standalone query before retrieval.
- Wrap each chunk with its id and source:
  `<source id="doc1:4" name="design.pdf" page="3">…</source>`
- Order chunks by score; dedupe near-identical chunks.

## Generation & citations
- Prompt templates in `app/generation/prompts.py` (or `.txt` files), versioned with a
  `PROMPT_VERSION` constant that is logged with every answer.
- System prompt: answer only from sources; cite ids inline like `[doc1:4]`; if insufficient, say so.
- Post-process: parse citations, drop any id not in the provided set, and if none remain on a
  factual answer, mark it ungrounded (see `llm-guardrails`).
- Stream tokens to the client; send citations as a final structured event.

## Must be tested
Chunker boundaries & metadata, embedding cache hit, retriever filter + threshold, context
budget truncation, citation parsing/validation. LLM is mocked in all of these.
