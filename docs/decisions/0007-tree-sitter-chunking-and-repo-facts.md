# 0007: tree-sitter chunking + extracted repo facts
Date: 2026-12-11   Status: accepted
## Context
- Fixed-size text splitting cuts functions in half; "list the endpoints / dependencies" questions need information spread over many files.
## Options
- A: Fixed-size character/token windows (+ trivial; − breaks code structure)
- B: tree-sitter at function/class/method boundaries with parent context (+ meaningful units with symbol + line range; − per-language work)
- C: B + "repo fact" chunks extracted at ingest (manifests, routes, file tree, README) (+ answers structure questions directly; − regex-based route extraction misses frameworks)
## Decision
- B + C. `CHUNKER=treesitter` (default), `line_window` for unsupported/text files and as a fallback (`CHUNK_MAX_LINES`=120, `CHUNK_OVERLAP_LINES`=10).
- Chunk header: file path, enclosing class, imports. Stored as `kind` code | text | repo_fact with `symbol`, `start_line`, `end_line`.
- `FACT_EXTRACTORS=manifests,routes,file_tree,readme`; facts are stored as `kind=repo_fact` chunks and put first for endpoint/dependency/structure intents (ADR 0008).
- Limits: 50 MB, 2000 files, 500 KB per file, .gitignore respected, binaries/vendored/lockfiles skipped.
## Why / trade-off
- Citations point at a function, not an arbitrary window.
- Languages/frameworks covered: tree-sitter: python, javascript, typescript, tsx, go, java (grammars in `chunkers/treesitter.py`). Routes: FastAPI, Flask (Blueprint), Express. Manifests: requirements*.txt, pyproject.toml, package.json, go.mod, Cargo.toml.
- Unsupported languages degrade to line windows.
## Evidence
- eval items "endpoints" (4) and "dependencies" (3) test the facts; numbers pending.
## Prod path
- more languages, Django/Spring routes, go.mod/pom/Cargo manifests (backlog).
