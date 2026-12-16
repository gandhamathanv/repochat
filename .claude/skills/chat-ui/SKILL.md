---
name: chat-ui
description: UI/UX standards for the conversational assistant frontend — layout, upload flow, streaming chat, citation display, states, accessibility. Use when building or changing anything in frontend/.
---

# Chat UI Standards

Prioritise function over polish.
Aim for clean, purposeful, and a few thoughtful product touches.

## Layout
- Left panel: sources/library (uploaded docs, status, delete, scope selector).
- Main: conversation. Bottom: composer (multi-line, Enter to send, Shift+Enter newline, disabled while streaming, stop button).
- Optional right drawer: opens the cited chunk in context when a citation is clicked.

## Must-have behaviours
- Upload with progress + per-file status (queued → ingesting → ready / failed with reason).
- Streaming answer rendering (markdown, code blocks), auto-scroll that respects user scroll.
- Inline citation chips `[1]` → hover/click shows source name, location, snippet.
- Clear refusal style when the answer isn't in the sources (not an error colour).
- Empty state with 3–4 example questions relevant to the chosen option (clickable).
- Error state with retry; network drop mid-stream handled.

## Product touches by option (pick 1–2, don't do all)
- Docs: scope chat to selected documents.
- Code: show file path + line range, copy-path button.
- Meetings: auto "Decisions / Action items" summary card per transcript; timestamp citations.
- Career: per-job fit card (match %, matched vs missing skills) with job selector.

## Engineering
- State: React hooks + context; no state library unless justified.
- `useChatStream` hook owns SSE parsing; components stay presentational.
- Design tokens (colours, spacing, radius) as CSS variables in one file; support dark mode if cheap.
- Accessibility: labelled controls, `aria-live="polite"` on streamed answer, keyboard reachable,
  visible focus, contrast AA.
