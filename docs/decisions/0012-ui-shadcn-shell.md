# 0012 — shadcn-style app shell

- Options: (a) restyle existing components only; (b) adopt the shadcn app shell (Sidebar, header, Sheet).
- Chosen: (b). Collapsible sidebar, sticky header with breadcrumb, source panel as aside on lg+ and Sheet below.
- Theme: strict monochrome tokens, dark by default, toggle persisted in localStorage (`codedocs-theme`), class applied by an inline script to avoid a flash. Only destructive states use colour; status uses icons and gray shades.
- Trade-off: more generated UI code (sidebar, sheet, card, badge, breadcrumb, skeleton) and one extra font package (Geist Mono) in exchange for a familiar, accessible layout with mobile and keyboard (Ctrl/Cmd+B) behaviour for free.
- Behaviour unchanged: hooks, api client and SSE contract untouched.
