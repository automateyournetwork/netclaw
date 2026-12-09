// Spec 210 T025 (FR-013, SC-006): every client labels personal and shared information.
// The scope comes from what the Border actually is, never from a client setting:
//  - a local profile is a single-user installation: everything is personal to its owner;
//  - an open-lab cloud Border shares conversations with everyone who can reach it;
//  - a named (protected) Border keeps workspace items, memory and suggestions personal,
//    and only reviewed, published team knowledge is shared.
export type Scope = "personal" | "shared";
export interface ScopeLabel {
  scope: Scope;
  label: string;
  detail: string;
}
export type ScopeSource =
  | "chat"
  | "canvas"
  | "workspace"
  | "memory"
  | "knowledge"
  | "suggestion";
interface ScopedConnection {
  profile?: { mode?: string };
  owner?: { openLab?: boolean };
}

const PERSONAL = "Personal",
  SHARED = "Shared";

export function scopeOf(
  source: ScopeSource,
  connection?: ScopedConnection,
): ScopeLabel {
  if (source === "knowledge")
    return {
      scope: "shared",
      label: SHARED,
      detail: "Published team knowledge: visible to your team after review.",
    };
  if (source === "chat" || source === "canvas") {
    if (connection?.profile?.mode === "remote-border" && connection.owner?.openLab)
      return {
        scope: "shared",
        label: SHARED,
        detail:
          "Open lab: everyone with access to this Border can see these conversations.",
      };
    if (connection?.profile?.mode === "remote-border")
      return {
        scope: "personal",
        label: PERSONAL,
        detail: "Your signed-in account only.",
      };
    return {
      scope: "personal",
      label: PERSONAL,
      detail: "This single-user installation.",
    };
  }
  if (source === "suggestion")
    return {
      scope: "personal",
      label: PERSONAL,
      detail: "Private until a reviewer approves publication.",
    };
  return {
    scope: "personal",
    label: PERSONAL,
    detail: "Your signed-in account only.",
  };
}

const escaped = (value: string) =>
  value.replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ]!,
  );

/** A visible badge for a webview body. */
export function scopeBadgeHtml(value: ScopeLabel): string {
  return (
    '<p class="scope-badge" role="note" data-scope="' +
    value.scope +
    '"><strong>' +
    escaped(value.label) +
    "</strong> · " +
    escaped(value.detail) +
    "</p>"
  );
}

/** The panel title carries the scope too, so it is visible on the tab. */
export function scopedTitle(title: string, value: ScopeLabel): string {
  return title + " (" + value.label + ")";
}

/** Prefix for quick-pick descriptions. */
export function scopeDescription(value: ScopeLabel, rest?: string): string {
  return rest ? value.label + " · " + rest : value.label;
}
