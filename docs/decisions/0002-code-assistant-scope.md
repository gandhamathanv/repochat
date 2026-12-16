# 0002: Scope the product as a code question-answering assistant
Date: 2026-12-11   Status: accepted
## Context
- The core loop is: provide content, ask questions, get grounded answers with verifiable citations.
- The project must run locally with one command.
## Options
- A: Chat with generic documents (+ broad; − least distinctive, citations are page/paragraph level)
- B: Code assistant over a repository (+ structured sources: files, symbols, line ranges make citations precise and checkable; − code-aware chunking needed)
- C: Meeting transcripts (− needs audio/transcripts)
## Decision
- B (RepoChat).
## Why / trade-off
- Citations are verifiable (path + lines + commit-pinned GitHub link).
- Needs tree-sitter + repo-structure extraction on top of plain RAG.
- Scope cut: public GitHub URL or .zip, one repo per chat, no auth/private repos.
## Prod path
- private repos (token handling), multi-repo questions, auth.
