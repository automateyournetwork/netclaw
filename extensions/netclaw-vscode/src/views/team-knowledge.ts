import * as vscode from "vscode";
import { randomUUID } from "node:crypto";
import type { Json } from "../client/hud";
import { installationIdentifier, OwnerClient } from "../client/owner";
import { scopeOf, scopeBadgeHtml } from "./scope-labels";

const kinds = [
  "topology",
  "inventory",
  "dependency",
  "procedure",
  "root_cause",
  "solution",
  "workaround",
  "standard",
  "incident",
];
const escaped = (v: unknown) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ]!,
  );
const display = (v: unknown, field: string) =>
  ["created", "reviewed", "checkedAt", "sourceAt"].includes(field) &&
  typeof v === "number" &&
  Number.isFinite(new Date(v).getTime())
    ? new Date(v).toISOString()
    : v == null
      ? "Unspecified"
      : typeof v === "object"
        ? JSON.stringify(v, null, 2)
        : String(v);
const rows = (v: unknown): Json[] => {
  if (
    !Array.isArray(v) ||
    v.some((row) => !row || !installationIdentifier(row.id))
  )
    throw Error("Invalid team knowledge response.");
  return v;
};
const button = (label: string, action: string, id = "") =>
  '<button type="button" data-action="' +
  escaped(action) +
  '" data-id="' +
  escaped(id) +
  '">' +
  escaped(label) +
  "</button>";
const details = (row: Json, fields: string[]) =>
  "<dl>" +
  fields
    .filter((k) => row[k] != null || (k === "stale" && k in row))
    .map(
      (k) =>
        "<dt>" +
        escaped(k) +
        "</dt><dd>" +
        escaped(display(row[k], k)) +
        "</dd>",
    )
    .join("") +
  "</dl>";
const metadata = [
  "kind",
  "title",
  "summary",
  "technologies",
  "devices",
  "profile",
  "confidence",
  "source",
  "sourceAt",
  "evidenceKind",
  "author",
  "reviewer",
  "created",
  "reviewed",
  "supersedes",
  "state",
  "stale",
  "reason",
  "duplicates",
];
const digest = (v: unknown): v is string =>
  typeof v === "string" && /^[a-f0-9]{64}$/.test(v);

export async function openTeamKnowledge(
  client: OwnerClient,
  scope: ReturnType<OwnerClient["workspaceSession"]>,
  token: vscode.CancellationToken,
  checkWorkspace: () => void,
) {
  const panel = vscode.window.createWebviewPanel(
    "netclaw.teamKnowledge",
    "Team knowledge",
    vscode.ViewColumn.Active,
    { enableScripts: true, localResourceRoots: [] },
  );
  let live = true,
    busy = false,
    generation = "",
    expiry: NodeJS.Timeout | undefined;
  let source: Json | undefined,
    draft: Json | undefined,
    preview: Json | undefined,
    selected: Json | undefined,
    entries: Json[] = [],
    view = "",
    searchQuery = "";
  const check = () => {
    checkWorkspace();
    if (
      !live ||
      token.isCancellationRequested ||
      (client.sessionState?.expires_ms ?? 0) <= Date.now()
    )
      throw Error("Your workspace session changed.");
  };
  const call = async (action: string, args: Json = {}) => {
    check();
    const response = await client.workspace(scope, { action, ...args });
    check();
    return response;
  };
  const clear = () => {
    source = draft = preview = selected = undefined;
    entries = [];
    searchQuery = "";
  };
  const render = (name: string, body: string, until?: number) => {
    check();
    view = name;
    generation = randomUUID();
    const nonce = randomUUID();
    clearTimeout(expiry);
    const end = Math.min(until ?? Infinity, client.sessionState!.expires_ms);
    const arm = () => {
      const remaining = end - Date.now();
      if (remaining <= 0) panel.dispose();
      else expiry = setTimeout(arm, Math.min(remaining, 2147483647));
    };
    arm();
    panel.webview.html =
      '<!DOCTYPE html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'nonce-' +
      nonce +
      "'; script-src 'nonce-" +
      nonce +
      '\'"><style nonce="' +
      nonce +
      '">body{max-width:50rem;padding:1rem 2rem}button,input,textarea,select{font:inherit;color:var(--vscode-input-foreground);background:var(--vscode-input-background);border:1px solid var(--vscode-contrastBorder,currentColor);padding:.4rem;margin:.3rem .5rem .3rem 0}button{cursor:pointer}label,dt{display:block;font-weight:bold;margin-top:.7rem}input,textarea,select{display:block;width:min(95%,36rem)}dd,pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:.25rem 0 .6rem}li{margin:.35rem 0}</style></head><body><h1>Team knowledge</h1>' +
      body +
      (name === "home" ? "" : button("Back to team knowledge", "home")) +
      '<script nonce="' +
      nonce +
      '">const api=acquireVsCodeApi();document.addEventListener("click",e=>{const b=e.target.closest("button[data-action]");if(!b)return;const form=document.querySelector("form");if(form&&b.dataset.action==="preview"&&!form.reportValidity())return;const fields=form?Object.fromEntries(new FormData(form)):{};api.postMessage({generation:' +
      JSON.stringify(generation) +
      ',action:b.dataset.action,id:b.dataset.id,fields});});document.addEventListener("submit",e=>e.preventDefault());</script></body></html>';
  };
  const home = (message = "") => {
    clear();
    render(
      "home",
      (message ? '<p role="status">' + escaped(message) + "</p>" : "") +
        scopeBadgeHtml(scopeOf("knowledge")) +
        scopeBadgeHtml(scopeOf("suggestion")) +
        button("Suggest a personal finding", "suggestions") +
        button("Choose personal memory", "memories") +
        button("Assigned reviews", "inbox") +
        '<form><label>Search published knowledge<input name="query" maxlength="1024" /></label>' +
        button("Search team knowledge", "search") +
        "</form>",
    );
  };
  const options = (values: string[], current: unknown) =>
    values
      .map(
        (v) =>
          "<option" +
          (v === current ? " selected" : "") +
          ">" +
          escaped(v) +
          "</option>",
      )
      .join("");
  const edit = () => {
    if (!source || !draft || source.expires <= Date.now()) throw Error();
    const field = (key: string, label: string, multi = false) =>
      "<label>" +
      label +
      (multi
        ? '<textarea rows="4" name="' +
          key +
          '"' +
          (key === "summary" ? " required" : "") +
          ">" +
          escaped(draft![key]) +
          "</textarea>"
        : '<input name="' +
          key +
          '" value="' +
          escaped(draft![key]) +
          '"' +
          (key === "title" ? " required" : "") +
          ">") +
      "</label>";
    render(
      "edit",
      "<h2>Draft a team finding</h2><h3>Private source</h3><pre>" +
        escaped(source.content) +
        '</pre><form><label>Kind<select name="kind">' +
        options(kinds, draft.kind) +
        "</select></label>" +
        field("title", "Title") +
        field("summary", "Summary", true) +
        field("recommendation", "Proposed recommendation", true) +
        field("technologies", "Technologies (comma separated)") +
        field("profile", "Verification profile") +
        field("supersedes", "Supersedes entry ID (optional)") +
        '<label>Confidence<select name="confidence">' +
        options(["low", "medium", "high"], draft.confidence) +
        "</select></label>" +
        button("Preview for team", "preview") +
        "</form>",
      source.expires,
    );
  };
  const onMessage = async (m: Json) => {
    if (!m || m.generation !== generation || busy || !live) return;
    busy = true;
    try {
      check();
      const action = m.action;
      if (action === "home") return home();
      if (
        view === "home" &&
        (action === "suggestions" || action === "memories")
      ) {
        entries = rows(
          (
            await call(
              action === "memories" ? "memory_list" : "knowledge_suggestions",
            )
          ).memories,
        ).filter(
          (r) =>
            installationIdentifier(r.revision) &&
            typeof r.content === "string" &&
            Number.isSafeInteger(r.expires) &&
            r.expires > Date.now(),
        );
        return render(
          "suggestions",
          (action === "memories"
            ? "<h2>Choose personal memory</h2>"
            : "<h2>Private suggestions</h2>") +
            (entries.length
              ? entries
                  .map((r) => "<p>" + button(r.content, "draft", r.id) + "</p>")
                  .join("")
              : "<p>No current personal findings.</p>"),
          Math.min(...entries.map((r) => r.expires)),
        );
      }
      if (view === "suggestions" && action === "draft") {
        source = entries.find((r) => r.id === m.id);
        if (!source) throw Error();
        draft = {
          kind: "solution",
          title: "",
          summary: "",
          recommendation: "",
          technologies: "",
          profile: "",
          confidence: "medium",
          supersedes: "",
        };
        return edit();
      }
      if (
        view === "edit" &&
        action === "preview" &&
        source &&
        source.expires > Date.now()
      ) {
        const f = m.fields;
        if (
          !f ||
          !kinds.includes(f.kind) ||
          !["low", "medium", "high"].includes(f.confidence) ||
          [
            "title",
            "summary",
            "recommendation",
            "technologies",
            "profile",
            "supersedes",
          ].some((k) => typeof f[k] !== "string")
        )
          throw Error();
        draft = {
          kind: f.kind,
          title: f.title.trim(),
          summary: f.summary.trim(),
          recommendation: f.recommendation.trim(),
          technologies: f.technologies.trim(),
          profile: f.profile.trim(),
          confidence: f.confidence,
          supersedes: f.supersedes.trim(),
        };
        const entry = {
          ...draft,
          technologies: draft.technologies
            .split(",")
            .map((v: string) => v.trim())
            .filter(Boolean),
          supersedes: draft.supersedes || null,
        };
        const result = await call("knowledge_preview", {
          memoryId: source.id,
          memoryRevision: source.revision,
          entry,
        });
        if (
          !installationIdentifier(result.id) ||
          !digest(result.digest) ||
          result.audience !== "knowledge:team" ||
          !result.entry ||
          typeof result.entry !== "object"
        )
          throw Error();
        preview = { ...result, submitted: entry };
        return render(
          "preview",
          "<h2>Confirm what the team will receive</h2>" +
            details(result.entry, [
              "kind",
              "title",
              "summary",
              "recommendation",
              "technologies",
              "profile",
              "confidence",
              "supersedes",
            ]) +
            details(result, [
              "audience",
              "author",
              "devices",
              "baseline",
              "source",
              "sourceAt",
              "evidenceKind",
              "id",
              "digest",
            ]) +
            button("Submit to independent review", "confirm") +
            button("Edit draft", "edit"),
          source.expires,
        );
      }
      if (view === "preview" && action === "edit") return edit();
      if (
        view === "preview" &&
        action === "confirm" &&
        preview &&
        source &&
        source.expires > Date.now()
      ) {
        const result = await call("knowledge_confirm", {
          id: preview.id,
          digest: preview.digest,
          memoryId: source.id,
          memoryRevision: source.revision,
          entry: preview.submitted,
        });
        if (result.id !== preview.id || typeof result.state !== "string")
          throw Error();
        return home("Proposal " + result.state + ".");
      }
      if (view === "home" && (action === "inbox" || action === "search")) {
        const inbox = action === "inbox";
        const query =
          typeof m.fields?.query === "string" ? m.fields.query.trim() : "";
        searchQuery = query;
        if (!inbox && !query) return home("Enter a search query.");
        entries = rows(
          (
            await call(
              inbox ? "knowledge_inbox" : "knowledge_search",
              inbox ? {} : { query },
            )
          ).entries,
        );
        return render(
          inbox ? "inbox" : "results",
          "<h2>" +
            (inbox ? "Assigned reviews" : "Published search results") +
            "</h2>" +
            (entries.length
              ? entries
                  .map((r) => "<p>" + button(r.title, "open", r.id) + "</p>")
                  .join("")
              : "<p>No entries found.</p>"),
        );
      }
      if ((view === "inbox" || view === "results") && action === "open") {
        const review = view === "inbox";
        const previous = entries.find((r) => r.id === m.id);
        if (!previous || !digest(previous.digest)) throw Error();
        const refreshed = await call(
          review ? "knowledge_inbox" : "knowledge_search",
          review ? {} : { query: searchQuery },
        );
        selected = rows(refreshed.entries).find(
          (r) =>
            r.id === previous.id &&
            r.digest === previous.digest &&
            r.state === previous.state,
        );
        if (!selected)
          return home("This entry changed. Reopen the review or search.");
        return render(
          review ? "review" : "entry",
          "<h2>" +
            escaped(selected.title) +
            "</h2>" +
            details(selected, [
              ...metadata,
              "id",
              "digest",
              ...(review ? ["recommendation"] : []),
            ]) +
            (review
              ? button("Approve publication", "approve") +
                button("Reject proposal", "reject")
              : button("Verify applicability", "verify")),
        );
      }
      if (
        view === "review" &&
        selected &&
        (action === "approve" || action === "reject")
      ) {
        const current = rows((await call("knowledge_inbox")).entries).find(
          (r) => r.id === selected!.id,
        );
        if (!current || current.digest !== selected.digest)
          return home("This assigned review changed. Reopen the inbox.");
        const result = await call("knowledge_decide", {
          id: selected.id,
          digest: selected.digest,
          decision: action,
        });
        if (result.id !== selected.id || typeof result.state !== "string")
          throw Error();
        return home("Decision recorded. Entry " + result.state + ".");
      }
      if (view === "entry" && selected && action === "verify") {
        const result = await call("knowledge_verify", {
          id: selected.id,
          digest: selected.digest,
        });
        return render(
          "verified",
          "<h2>" +
            escaped(selected.title) +
            "</h2>" +
            details(selected, metadata) +
            details(result, [
              "verified",
              "stale",
              "checkedAt",
              "evidenceKind",
              "reason",
              ...(result.verified === true && result.stale === false
                ? ["recommendation"]
                : []),
            ]),
        );
      }
    } catch {
      if (live && !token.isCancellationRequested) {
        try {
          home(
            "The Border could not confirm that action. Refresh the review or search before continuing.",
          );
        } catch {
          panel.dispose();
        }
      }
    } finally {
      busy = false;
    }
  };
  const done = new Promise<void>((resolve) =>
    panel.onDidDispose(() => {
      live = false;
      clear();
      resolve();
    }),
  );
  const listener = panel.webview.onDidReceiveMessage(onMessage);
  const cancelled = token.onCancellationRequested(() => panel.dispose());
  try {
    home();
    await done;
  } finally {
    clearTimeout(expiry);
    listener.dispose();
    cancelled.dispose();
    panel.dispose();
  }
}
