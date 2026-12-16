# 0014 — File viewer and `@` list paging


## Context
- Users want to browse the indexed repo (sidebar tree, click a file, read it whole) and to page through more than 5 `@` matches.
- The checkout is deleted after ingest (security), so nothing on disk can be read later.

## Options considered (where does the file text come from?)
- Rebuild from chunks: no new storage, but chunks overlap and have gaps, so the result is wrong for exactly the files people open.
- Keep the checkout on disk: reverses the "delete the source after ingest" decision and widens the attack surface.
- Store each file's masked whole text in Postgres (`file_contents`, FK cascade on repo delete): chosen.

## Decision
- Ingest keeps the same masked text it hands to the chunker (never the raw text) and writes it in the store step with the chunks, replacing the repo's rows in one transaction.
- `GET /api/repos/{id}/files/content?path=` reuses the mention path normaliser (422 on `..`, absolute, NUL) and `ensure_repo_ready` (409); a missing row is 404 `file_not_found`.
- The GitHub link is built by one shared helper (`blob_url`) that chat sources also use.
- Frontend: tree built client-side from the file list `@` already fetches; the viewer shares the right panel with the cited-source panel (one open at a time); "Ask about this file" pins `@path` through a composer handle.
- `@` list: rank all candidates once per query, show a growing slice (5, then +5 on ArrowDown past the end, "more" row or scroll to the bottom), reset on query change.

## Trade-offs
- More DB space (about one extra copy of the indexed text per repo; bounded by `MAX_FILE_BYTES` per file).
- Repos indexed before this change have no rows: the viewer says to re-index.
- Plain rendering, no syntax highlighting, no virtualisation (backlog).
