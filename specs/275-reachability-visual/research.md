# Research

- **Mermaid:** flowchart labels in double quotes accept `<br/>`. Node identifiers must be plain, and `click` lines or `%%{init}%%` directives could change behavior, so labels are stripped of directive characters and identifiers never carry device text. Mermaid 11 parsed and rendered the generated chart (headless Chrome, 2026-12-20).
- **HTML:** a `default-src 'none'` CSP with inline styles allowed keeps the report inert when opened from a file or attached to a ticket. All values pass through `html.escape(quote=True)`.
- **SVG:** `<title>` children give native tooltips with no script. `xml.etree` parsing in the tests proves that escaped device text cannot break the structure.
