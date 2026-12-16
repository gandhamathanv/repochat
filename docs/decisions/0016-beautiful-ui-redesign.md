# 0016 — Beautiful UI redesign (vendored components, token bridge)

- Goal: upgrade the look of the chat UI using the components and palette of beautifului.dev (MIT, © 2026 Shane Levine), a gallery of primitives made for AI interfaces. Supersedes the strict black-and-white theme of 0012; the shadcn app shell mechanics from 0012 stay.
- Options: (a) install the registry items with the shadcn CLI; (b) vendor (copy) only the needed component sources and adapt them; (c) keep our components and only copy the palette.
- Chosen: (b). Sources live in `frontend/src/components/bui/` with the MIT notice and source URL in each file and the full licence in `bui/LICENSE`.
- Why not (a): its `foundation.css` redefines `--accent` (clashes with shadcn's hover surface), adds global `html/body/a/button` rules, re-imports Tailwind and pulls `shadow-plugin`; several items also need extra packages (`glimm`, `iconoir-react`, `@central-icons-react`, `liveline`).
- Why not (c): the AI-specific parts (loading state, thinking trace, context cards, prompt bar, task rows) are most of the value.
- Token bridge: `frontend/src/styles/bui-tokens.css` holds Beautiful UI's light/dark values; the blue accent is renamed `--brand*`; shadcn variables (`--background`, `--card`, `--muted`, `--accent`, `--border`, `--ring`, `--sidebar-*` …) are remapped onto them so existing shadcn primitives pick up the palette. Shadows copied as plain CSS variables; only the needed keyframes, behind `prefers-reduced-motion`.
- Dependencies: one added, `@fontsource-variable/inter` (pinned), because the reference design is tuned for Inter; Geist Mono kept for code. No other packages; icons stay lucide.
- Behaviour unchanged: hooks, `api/client.ts`, SSE contract and citation rules (`lib/citations.ts`) untouched. New UI only shows data already on the wire (e.g. the thinking trace uses `done.timings_ms` and usage steps; indexing stages derive from repo `status`/`progress`). No backend change.
- Not used (no matching feature, would be unrequested): approval/recommendation cards, diff, tables, flowchart, insight cards, selection actions, agent screen.
- Trade-off: more component code to own and keep in sync by hand (no `shadcn add` updates); demo-data defaults stripped and props made required, so upstream changes need manual porting.

## Follow-up: UI/UX audit (2026-12-11)
- Audit of every screen (desktop + mobile, dark + light) against the `frontend-design` skill; 18 items, frontend only, palette/fonts unchanged.
- Fixed a misleading state: a gate refusal no longer shows "Wrote the answer · model" in the trace (no model ran) and hides the 0-token pill; refusals add a next-step hint and example questions.
- Added basics: New chat, first-run state with the URL field inline (shared `AddRepoForm`), commit link, sidebar footer facts, Retry with countdown on rate limits, Wrap lines + wider code panel, mobile overflow menu, single sidebar toggle.
- Accessibility: `--ink-3` raised from ~2.6:1 (light) / ~3.5:1 (dark) to ≥4.7:1 for text; old value kept as `--ink-4` for non-text; `--red-ink` for error text.
- Compact source rows by default (snippet on expand) so actions stay visible after an answer.
- Found during review: citations inside headings rendered as literal `[n]`; fixed.
