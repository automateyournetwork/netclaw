# Spec 275: visual output with supporting evidence (issue #481 milestone 23; AC36) — 2.1.52

#481 stays open.

- **FR-1:** `reachability/render.py` renders a result dictionary as `mermaid`, `svg` or `html`. Each rendering is a view of the same result and adds no conclusion of its own.
- **FR-2 (Mermaid):** a `flowchart LR` with:
  - a title (the flow, the verdict and its scope);
  - one subgraph per path (id, direction, status), with one node per hop coloured by decision and edges labelled with egress and next hop;
  - root causes attached to the dropping hop;
  - one node per load-balancer leg.

  Identifiers come from positions. Labels are stripped of quotes, brackets, pipes, backticks, angle brackets, `#`, `;` and newlines.
- **FR-3 (SVG):** well-formed and self-contained: the verdict banner, one lane per path, one box per hop with a `<title>` tooltip (detail and evidence id, class, observation), the egress on the arrows, and a legend. At most 12 paths and 24 hops; more are said to be in the structured result.
- **FR-4 (HTML):** self-contained and script-free (CSP `default-src 'none'`). It holds the verdict and scope, a read-only notice, the SVG, root causes, contributing factors, hypotheses, recommendations, policy decisions, transformations, load-balancer legs, conflicts, limitations, the evidence table (id, class, device, source, observation, summary, age, stale) and the explanation.
- **FR-5 (untrusted text):** device text is escaped for each format. No device string becomes markup, an attribute, a link, a script or a Mermaid directive.
- **FR-6 (where):** CLI `--output mermaid|svg|html`. MCP `reachability_analyze(visual=...)` adds `visual: {format, content}`, rendered from the same fitted result. Any other format is `invalid_request`.
- **FR-7 (fix):** NetScaler ACL and unserved-port drops write their reason into the hop, so the single blocked-path root cause carries it, with no duplicate or stale cause.
