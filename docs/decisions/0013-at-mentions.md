# 0013 — @ file/folder mentions

- Goal: let the user point a question at specific code by typing `@` in the composer (files and folders of the selected repo).
- Options for what a mention does: (a) only a UI hint added to the query text; (b) hard filter, search only inside the mention; (c) pin the mentioned chunks as sources and let normal hybrid search fill the rest.
- Chosen: (c). Pinned chunks go first (ranked by cosine to the question, budget `MENTION_MAX_CHUNKS`, default `TOP_K // 2`, raised to one slot per mention; each mentioned file/folder is represented by its best chunk before extra chunks of the same file), then repo facts, then fused hits, de-duplicated. A mention never ends in a refusal; a typo that matches nothing is ignored and logged.
- Why not (b): a wrong or too narrow mention would hide the real answer; (c) degrades to normal search.
- File list: one `GET /api/repos/{id}/files` per repo, cached in the UI; folders derived from path prefixes; fuzzy matching is a small dependency-free scorer (2,000 files max, so no index needed).
- Backend: new `RepoFiles` part (interface + `postgres` implementation, `REPO_FILES` env var, wired in the container). Mention ranking uses exact cosine distance, not the HNSW index, because HNSW post-filters and would return too few rows for a small path set. Folder prefixes are matched with `LIKE` after escaping `%`, `_`, `\`.
- Safety: paths are normalised and `..`, absolute paths and NUL are rejected (422); at most `MAX_MENTIONS` per request; all SQL is parameterised. The mention only selects rows of the already selected repo.
- Trade-off: pinned chunks can take up to half of the sources, so a broad folder mention can crowd out other results; the budget is configurable. Mentions are not part of the rewritten query: the rewrite sees the raw `@path` text only.
