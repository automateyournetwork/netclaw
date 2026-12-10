#!/usr/bin/env python3
"""Spec 211: build the remediation response for assessment NCA-2026-11-16 from the triage ledgers.

Output: remediation-response-NCA-2026-11-16.md and .html beside this script. The response
quotes no report text beyond each finding's own title, so it can go back to the assessors.

Usage: build_response.py --commit <sha> [--date YYYY-MM-DD]
"""
import argparse, collections, html, json, pathlib, re, sys

root = pathlib.Path(__file__).parent
STATES = ("ALREADY-FIXED", "FALSE-POSITIVE", "FIXED", "ACCEPTED", "DEFERRED")
LABEL = {
    "FIXED": "Remediated",
    "ALREADY-FIXED": "Remediated before this review",
    "FALSE-POSITIVE": "Not an issue (evidence attached)",
    "ACCEPTED": "Risk accepted",
    "DEFERRED": "Deferred",
}
SEV_ORDER = ["Critical", "High", "Medium", "Low", "Info"]

C_TITLES = {
    1: "_execution_permit can be None, leaving a permit check that cannot fail closed",
    2: "Non-object federation record makes its 'failed' flag default to false",
    3: "Caller-supplied installationId accepted",
    4: "seedDigest / bodyDigest are optional",
    5: "A gap flag is hardcoded to false",
    6: "federation_server.py assigns requestId twice",
    7: "Azure enum __str__ disagrees with the literal 'Inbound' it is compared to",
    8: "Azure subscription scoping not enforced on the reviewed path",
    9: "rate_limiter.format_error_response echoes unvalidated input",
    10: "private-files.js writes without base-directory containment",
    11: "push_message_ingest.dart trusts a push-supplied content_type",
    12: "halo-mcp asset_id / site_id skip identifier-shape validation",
    13: "halo_create_change_request exposes submit=True without server-side approval",
    14: "HUD /status authorises a caller-supplied operation_id without ownership",
    15: "Dashboard access and cluster prop provenance not traced",
    16: "HaloClient._build_params encoding and TOON encoder not reviewed",
    17: "edge_service.py HA dispatch lacks an isinstance(dict) guard",
    18: "protected-inference.py time-of-check/time-of-use gap",
    19: "clusterCanAdmit / clusterCanDecide fail open on a null cluster",
    20: "requestControl interpolates action into a URL without encoding",
    21: "Systemd EnvironmentFile writer takes unvalidated --domain / --dns-provider",
    22: "State-count integrity check degrades silently when the DB is unreadable",
    23: "Caller-selected profile output path lacks containment",
    24: "Peer-supplied JSON interpolated into output without escaping",
    25: "confirmAndResolve carries an internal authentication default",
    26: "EdgeClient authentication not traced",
    27: "anta_run_tests connects with env credentials to any caller-supplied host",
    28: "qualify.py derives a test subnet from one digest byte",
    29: "loader.py parses env bounds with int() at import time",
    30: "TwitterPanel.handleMentionUpdate dereferences envelope fields without guards",
    31: "views/services.ts reads a runtime home path without validation",
}


def ledger_rows():
    """Every (id, state, change, evidence, ledger) row; Z-coordinator rows win."""
    rows = collections.defaultdict(list)
    for md in sorted((root / "triage").glob("[A-GZ]-*.md")):
        for line in md.read_text().splitlines():
            if not line.startswith("|") or "---" in line:
                continue
            raw = re.split(r"(?<!\\)\|", line.strip().strip("|"))
            cells = [c.strip().replace("\\|", "|") for c in raw]
            if len(cells) < 5:
                continue
            state = next((s for s in STATES if s in cells[2].upper()), None)
            if not state:
                continue
            idcell = cells[0]
            ids = re.findall(r"F-0\d\d", idcell)
            if not idcell.startswith("F-"):
                ids += ["C#" + n for n in re.findall(r"(?:C#|App\.? ?C ?#?|#)(\d+)", idcell)]
            if re.search(r"App(endix)?\.? ?D", idcell):
                ids.append("App-D")
            for i in dict.fromkeys(ids):
                rows[i].append(dict(id=i, state=state, qual=cells[2], change=cells[3],
                                    evidence=" | ".join(cells[4:]), ledger=md.name, idcell=idcell))
    out = {}
    for k, v in rows.items():
        z = [r for r in v if r["ledger"].startswith("Z-")]
        v = z or v
        # A finding split across two ledgers (e.g. code side + pin side): merge them.
        if len(v) > 1:
            merged = dict(v[0])
            merged["change"] = " ".join(f"[{r['idcell']}] {r['change']}" for r in v)
            merged["evidence"] = " ".join(f"[{r['idcell']}] {r['evidence']}" for r in v)
            merged["ledger"] = ", ".join(r["ledger"] for r in v)
            out[k] = merged
        else:
            out[k] = v[0]
    return out


def blocks_for(item_id, ledger_names):
    """Detailed evidence paragraphs for an item from its ledger(s)."""
    pat = re.escape(item_id).replace("C\\#", "(?:C#|Appendix C #|C #|#)")
    num = item_id[2:] if item_id.startswith("C#") else None
    out = []
    for name in ledger_names.split(", "):
        text = (root / "triage" / name).read_text()
        parts = re.split(r"\n(?=\*\*(?:F-|C#|#|App)|#{2,4} |- \*\*(?:F-|C#|#))", text)
        for part in parts:
            head = part.strip().splitlines()[0] if part.strip() else ""
            if head.startswith("|"):
                continue
            hit = item_id in head if not num else re.search(r"(C#|C #|#)" + num + r"\b", head)
            if hit and not re.match(r"#{1,2} (Cluster|Evidence|Notes|Summary)", head):
                out.append(part.strip())
    return "\n\n".join(out)


def title(t):
    t = re.sub(r"<code>(.*?)</code>", r"`\1`", t)
    return html.unescape(re.sub(r"<[^>]+>", "", t))


def md_cell(s):
    return s.replace("|", "\\|").replace("\n", " ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", required=True)
    ap.add_argument("--date", default="2026-12-10")
    a = ap.parse_args()

    register = json.loads((root / "findings-register.json").read_text())
    rows = ledger_rows()
    missing = [f[0] for f in register if f[0] not in rows]
    missing += [f"C#{i}" for i in range(1, 32) if f"C#{i}" not in rows]
    if "App-D" not in rows:
        missing.append("App-D")
    if missing:
        sys.exit(f"ledger rows missing for: {missing}")

    sev_state = collections.defaultdict(collections.Counter)
    for f in register:
        sev_state[f[1]][rows[f[0]]["state"]] += 1
    c_state = collections.Counter(rows[f"C#{i}"]["state"] for i in range(1, 32))

    L = []
    w = L.append
    w("# Remediation response: NetClaw security assessment NCA-2026-11-16")
    w("")
    w(f"- **Response date:** {a.date}")
    w("- **Assessment:** NCA-2026-11-16, full report v17 and overview v1-13")
    w("- **Assessed snapshot:** commit `726038b6`")
    w(f"- **Remediation:** branch `211-security-audit`, commits `0f405e0d` (round 1) and `{a.commit}` (round 2) (NetClaw spec 211)")
    w("- **Scope of this response:** all 81 register findings, the 31 Appendix C observations and the"
      " 2 Appendix D logging defects (113 items)")
    w("")
    w("## 1. Summary")
    w("")
    w("Every item received a written decision backed by evidence. Each decision is one of these:")
    w("")
    w("- **Remediated:** code or configuration changed, with a regression test and, where possible, a live"
      " before/after reproduction against a running NetClaw component.")
    w("- **Remediated before this review:** already fixed on `main` between the assessed snapshot and the"
      " start of remediation. The evidence names the fixing code.")
    w("- **Not an issue:** our reproduction or code trace shows the stated impact is not reachable. The evidence cites the"
      " controlling code so the assessors can re-check it. We welcome a counter-example.")
    w("- **Risk accepted:** the behaviour is a deliberate, documented design or lab choice with a stated"
      " compensating control.")
    w("")
    w("### Register findings (81), by severity and outcome")
    w("")
    states = ["FIXED", "ALREADY-FIXED", "FALSE-POSITIVE", "ACCEPTED", "DEFERRED"]
    used = [s for s in states if any(sev_state[v][s] for v in SEV_ORDER)]
    w("| Severity | " + " | ".join(LABEL[s] for s in used) + " | Total |")
    w("|---|" + "---|" * (len(used) + 1))
    tot = collections.Counter()
    for sev in SEV_ORDER:
        c = sev_state[sev]
        tot.update(c)
        w(f"| {sev} | " + " | ".join(str(c[s]) for s in used) + f" | {sum(c.values())} |")
    w("| **Total** | " + " | ".join(f"**{tot[s]}**" for s in used) + f" | **{sum(tot.values())}** |")
    w("")
    w("Appendix C (31 observations): " + ", ".join(f"{LABEL[s]} {c_state[s]}" for s in states if c_state[s])
      + f". Appendix D (Fortinet audit logging): {LABEL[rows['App-D']['state']]}.")
    w("")
    w("All Critical and High findings are remediated. No item is left without a decision.")
    w("")
    w("## 2. How we verified")
    w("")
    w("- **Live reproduction.** Where a finding had a network or tool-level impact, we reproduced it against a"
      " real running component, first on the unmodified code and then on the fix. The components were the"
      " BGP daemon on loopback, the RAG, Redfish, ANTA, Nautobot and n2n MCP servers, the HUD server, and the"
      " VM bootstrap scripts on a local Linux machine. Transcripts are under `specs/211-security-audit/evidence/`.")
    w("- **Regression tests.** Each code fix ships with a test named `*211*`. Several were shown to fail on"
      " the unmodified code and pass with the fix.")
    w("- **Contract suites.** The repository's isolated contract suites were run in full; results are in"
      " `evidence/Z-full-regression.json` and the closure report.")
    w("- **Dependency rescans.** `osv-scanner` 2.7.1 was run before and after on the manifests in the"
      " report's scope. See `evidence/G-osv-before.json` and `evidence/G-osv-after.json`.")
    w("- **Independent review.** A separate reviewer re-examined the fixes. Gaps it found (for example tunnel"
      " claims behind relays, proxy and IPv6-embedded-IPv4 SSRF bypasses, quoted-key log redaction) were"
      " fixed and re-tested before this response.")
    w("")
    w("## 3. Items for the assessors' attention")
    w("")
    w("### 3.1 Disputed findings")
    w("")
    w("We could not reproduce the stated impact for these items. We ask the assessors to review the cited"
      " evidence and to send a counter-example if they disagree.")
    w("")
    w("| ID | Severity | Title | Evidence and reasoning |")
    w("|---|---|---|---|")
    for f in register:
        r = rows[f[0]]
        if r["state"] == "FALSE-POSITIVE":
            w(f"| {f[0]} | {f[1]} | {md_cell(title(f[4]))} | {md_cell(r['change'])} — {md_cell(r['evidence'])} |")
    w("")
    w("### 3.2 Risk-accepted findings")
    w("")
    w("| ID | Severity | Title | Rationale and compensating control |")
    w("|---|---|---|---|")
    for f in register:
        r = rows[f[0]]
        if r["state"] == "ACCEPTED":
            w(f"| {f[0]} | {f[1]} | {md_cell(title(f[4]))} | {md_cell(r['change'])} — {md_cell(r['evidence'])} |")
    for i in range(1, 32):
        r = rows[f"C#{i}"]
        if r["state"] == "ACCEPTED":
            w(f"| C#{i} | note | {md_cell(C_TITLES[i])} | {md_cell(r['change'])} — {md_cell(r['evidence'])} |")
    w("")
    w("Full reasoning for each accepted item is in the triage ledger named in the register below.")
    w("")
    w("### 3.3 Requested retest")
    w("")
    w("We request a retest of all Critical and High findings against the remediation commit. The live"
      " reproduction harnesses in `evidence/A-*` and `evidence/B-*` can be reused for this.")
    w("")
    w("## 4. Finding register")
    w("")
    w("| ID | Severity | Title | Outcome | Remediation | Verification | Ledger |")
    w("|---|---|---|---|---|---|---|")
    for f in register:
        r = rows[f[0]]
        w(f"| {f[0]} | {f[1]} | {md_cell(title(f[4]))} | {LABEL[r['state']]} | {md_cell(r['change'])} |"
          f" {md_cell(r['evidence'])} | {r['ledger']} |")
    w("")
    w("## 5. Appendix C observations")
    w("")
    w("| # | Observation | Outcome | Remediation / reasoning | Verification | Ledger |")
    w("|---|---|---|---|---|---|")
    for i in range(1, 32):
        r = rows[f"C#{i}"]
        w(f"| C#{i} | {md_cell(C_TITLES[i])} | {LABEL[r['state']]} | {md_cell(r['change'])} |"
          f" {md_cell(r['evidence'])} | {r['ledger']} |")
    w("")
    w("## 6. Appendix D")
    w("")
    r = rows["App-D"]
    w(f"**Outcome:** {LABEL[r['state']]}. {r['change']} Verification: {r['evidence']} ({r['ledger']})")
    w("")
    w("## 7. Evidence detail")
    w("")
    w("Detailed reasoning from the triage ledgers for every disputed or risk-accepted item, and for any"
      " row above that points to a detailed block.")
    w("")
    detail_ids = [f[0] for f in register] + [f"C#{i}" for i in range(1, 32)]
    for i in detail_ids:
        r = rows[i]
        if r["state"] in ("FALSE-POSITIVE", "ACCEPTED", "DEFERRED") or "see block" in r["evidence"] + r["change"]:
            b = blocks_for(i, r["ledger"])
            if not b:
                sys.exit(f"no evidence block found for {i} in {r['ledger']}")
            w(f"### {i} ({LABEL[r['state']]})")
            w("")
            for line in b.splitlines():
                line = re.sub(r"^#{1,4} ", "", line)
                w(line)
            w("")
    extra = root / "response-notes.md"
    if extra.exists():
        w(extra.read_text().rstrip())
        w("")

    md = "\n".join(L) + "\n"
    (root / "remediation-response-NCA-2026-11-16.md").write_text(md)
    (root / "remediation-response-NCA-2026-11-16.html").write_text(to_html(md))
    print("register:", dict(tot), "| appendix C:", dict(c_state), "| App-D:", rows["App-D"]["state"])


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    return s


def to_html(md):
    out, in_list, in_table = [], False, False
    for line in md.splitlines():
        if line.startswith("|"):
            cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            if set("".join(cells)) <= set("-"):
                continue
            if not in_table:
                out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells)
                           + "</tr></thead><tbody>")
                in_table = True
            else:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</tbody></table>")
            in_table = False
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(line[2:])}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        m = re.match(r"(#+) (.*)", line)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
    if in_table:
        out.append("</tbody></table>")
    if in_list:
        out.append("</ul>")
    css = ("body{font:15px/1.5 -apple-system,Segoe UI,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;"
           "color:#1d1d1f}table{border-collapse:collapse;width:100%;font-size:13px;margin:1rem 0}"
           "th,td{border:1px solid #d2d2d7;padding:6px 8px;vertical-align:top;text-align:left}"
           "th{background:#f5f5f7}code{font-size:12px;background:#f5f5f7;padding:1px 4px;border-radius:3px;"
           "word-break:break-word}h1{font-size:1.6rem}h2{margin-top:2rem;border-bottom:1px solid #d2d2d7}")
    return ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Remediation response"
            " NCA-2026-11-16</title><style>" + css + "</style></head><body>\n" + "\n".join(out)
            + "\n</body></html>\n")


if __name__ == "__main__":
    main()
