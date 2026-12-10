import * as vscode from "vscode";
import { createHash } from "node:crypto";
import { HudClient, Runtime, Json } from "../client/hud";
import { ConnectionProfile, hostContext } from "../state/profiles";
import { OwnerClient, OwnerError, cloudExecutionMode, ownerCanonical, pendingRevoke, transientOwnerError } from "../client/owner";
import type { ClusterBinding } from "../client/cluster";
import { remoteHudFeatures } from "../client/remote-hud";
import { borderVersionGate } from "../client/version";
export type Identity = Runtime & { harness: { type: "openclaw" | "hermes" } };

/** Selecting an active cloud row opens its view without replacing its authority. */
export async function selectConnectionProfile(
  profile: ConnectionProfile,
  connection: Connection,
  connect: (profile: ConnectionProfile) => Promise<unknown>,
  openCloud: () => Promise<unknown>,
) {
  const active = connection.profile;
  const sameCloud = profile.mode === "remote-border" && connection.ready && connection.owner &&
    active?.mode === "remote-border" && active.id === profile.id && active.context === profile.context &&
    active.url === profile.url && active.installationId === profile.installationId && active.harness === profile.harness && active.access === profile.access;
  if (!sameCloud) await connect(profile);
  if (profile.mode === "remote-border") await openCloud();
}

/** SecretStorage keys derived for one profile: the cloud session, its pending revocation and the local session. */
export function sessionKeys(profile: ConnectionProfile) {
  const scope = [profile.context, profile.url, profile.installationId || ""];
  if (profile.access === "named-local" && profile.cluster) scope.push(profile.cluster.pin.cluster_id, profile.cluster.pin.generation, profile.cluster.pin.anchor_key_id);
  const digest = createHash("sha256").update(scope.join("|")).digest("hex");
  return {
    owner: "owner-session." + digest,
    pendingRevoke: "pending-revoke." + digest,
    local: "session." + createHash("sha256").update(`${profile.context}|${profile.url}|${profile.installationId || ""}`).digest("hex"),
  };
}

export class Connection implements vscode.Disposable {
  client?: HudClient;
  owner?: OwnerClient;
  profile?: ConnectionProfile;
  identity?: Identity;
  private serial = 0;
  readonly changed = new vscode.EventEmitter<void>();
  readonly contexts = new Map<
    string,
    { id: string; name: string; content: string; size: number }
  >();
  constructor(private readonly secrets: vscode.SecretStorage, private saveCluster: (p: ConnectionProfile, c: ClusterBinding) => Promise<void> = async () => {}) {}
  get generation() {
    return this.serial;
  }
  get ready() {
    return Boolean((this.client || this.owner) && this.identity && vscode.workspace.isTrusted);
  }
  async connect(profile: ConnectionProfile): Promise<Identity> {
    if (!vscode.workspace.isTrusted)
      throw Error("Trust this workspace before connecting.");
    if (profile.context !== hostContext())
      throw Error("This profile belongs to another extension host.");
    if (process.platform === "win32" && profile.mode !== "remote-border")
      throw Error(
        "Open the intended WSL distribution or a Remote SSH workspace first.",
      );
    this.disconnect();
    const generation = this.serial;
    if (profile.mode === "remote-border") {
      if (!profile.installationId || profile.harness !== "openclaw") throw Error("The expected cloud Border identity is required.");
      const keys = sessionKeys(profile), key = keys.owner;
      const client = new OwnerClient(profile.url, profile.installationId, async cookie => {
        if (cookie) await this.secrets.store(key, cookie); else await this.secrets.delete(key);
      }, () => this.changed.fire(), profile.access, profile.cluster, async cluster => {
        if (this.serial !== generation) throw Error("Connection changed during cluster verification.");
        await this.saveCluster(profile, cluster);
        profile = {...profile, cluster};
        if (this.profile?.id === profile.id) this.profile = profile;
      });
      let hud: HudClient | undefined;
      try {
        const runtime = await client.connect();
        if (profile.cloudExecution && profile.cloudExecution !== cloudExecutionMode(runtime) || profile.cloudPrincipal && ownerCanonical(profile.cloudPrincipal) !== ownerCanonical(client.principal)) throw Error("The saved Border execution mode or operator changed. Review this connection; retained work is unchanged.");
        if (client.openLab && runtime.capabilities.remoteHud) {
          remoteHudFeatures(runtime);
          hud = new HudClient(profile.url, profile.installationId, undefined, "remote-hud");
          await hud.connect();
        }
        if (!client.openLab) {
          await this.retryPendingRevoke(profile, keys.pendingRevoke);
          const cookie = await this.secrets.get(key);
          // Spec 209 CLI-01: stay connected when the session check fails transiently; the cookie is kept.
          if (cookie) { client.restoreCookie(cookie); try { await client.inspectSession(); } catch (error) { if (!(error instanceof OwnerError && (error.status === 401 || transientOwnerError(error)))) throw error; } }
        }
        if (this.serial !== generation || !vscode.workspace.isTrusted) throw Error("Connection cancelled.");
        this.owner = client; this.client = hud; this.profile = profile;
        this.identity = { ...(hud?.runtime || runtime), harness: { type: runtime.kind } };
        const notice = borderVersionGate(runtime as Json).notice;
        if (notice) void vscode.window?.showWarningMessage?.(notice);
        this.changed.fire(); return this.identity;
      } catch (error) { hud?.close(); client.close(); throw error; }
    }
    if (profile.mode !== undefined && profile.mode !== "local") throw Error("Unsupported connection mode.");
    const key = sessionKeys(profile).local;
    const client = new HudClient(
      profile.url,
      profile.installationId,
      async (cookie) => {
        if (cookie) await this.secrets.store(key, cookie);
        else await this.secrets.delete(key);
      },
    );
    const cookie = await this.secrets.get(key);
    if (cookie) client.restoreCookie(cookie);
    try {
      const runtime = await client.connect();
      if (profile.harness && runtime.kind !== profile.harness)
        throw Error(
          "The saved installation returned a different harness. Review a new connection.",
        );
      if (this.serial !== generation || !vscode.workspace.isTrusted)
        throw Error("Connection cancelled.");
      this.client = client;
      this.profile = profile;
      this.identity = { ...runtime, harness: { type: runtime.kind } };
      this.changed.fire();
      return this.identity;
    } catch (error) {
      client.close();
      throw error;
    }
  }
  bound() {
    if (this.profile?.mode === "remote-border" && !this.client) throw Error("This cloud Border supports protected owner operations only. Select a local profile for these controls.");
    const generation = this.serial,
      client = this.client;
    if (!client || !this.ready)
      throw Error("Connect to a trusted existing NetClaw first.");
    const current = () => {
      if (!this.ready || this.serial !== generation || this.client !== client)
        throw Error(
          "Connection changed. Review this action again for the selected installation.",
        );
    };
    return {
      client,
      current,
      run: async <T>(work: () => Promise<T>) => {
        current();
        const result = await work();
        current();
        return result;
      },
    };
  }
  ownerBound() {
    const generation = this.serial, client = this.owner;
    if (!client || !this.ready || this.profile?.mode !== "remote-border") throw Error("Connect to an explicit cloud Border profile first.");
    const current = () => {
      if (!this.ready || this.serial !== generation || this.owner !== client) throw Error("Cloud connection changed. Review the selected Border again.");
    };
    return { client, current, run: async <T>(work: () => Promise<T>) => { current(); const result = await work(); current(); return result; } };
  }
  async request<T = Json>(
    method: string,
    route: string,
    body?: unknown,
    timeout?: number,
  ): Promise<T> {
    const b = this.bound();
    return b.run(() => b.client.request<T>(method, route, body, timeout));
  }
  /** Spec 209 CLI-08: sign out locally; keep an unconfirmed server revocation to retry on connect. */
  async signOut(): Promise<{ revoked: boolean; until?: number }> {
    const owner = this.owner, profile = this.profile;
    if (!owner || !profile) throw Error("Connect to a cloud Border first.");
    const result = await owner.logout();
    if (result.revoked) return { revoked: true };
    if (result.pending.expires_ms > Date.now()) await this.secrets.store(sessionKeys(profile).pendingRevoke, JSON.stringify(result.pending));
    return { revoked: false, until: result.pending.expires_ms };
  }
  private async retryPendingRevoke(profile: ConnectionProfile, key: string) {
    const saved = await this.secrets.get(key);
    if (saved === undefined) return;
    const record = pendingRevoke(saved);
    if (!record || record.expires_ms <= Date.now()) { await this.secrets.delete(key); return; }
    // A dedicated client: its refusals must never touch the current saved session. Best effort only.
    try {
      const revoker = new OwnerClient(profile.url, profile.installationId!, async () => {}, () => {}, profile.access, profile.cluster);
      if (await revoker.revokeSaved(record.cookie)) await this.secrets.delete(key);
    } catch { /* retried on the next connect until it expires */ }
  }
  /** Spec 209 CLI-09: Remove connection revokes when connected and deletes every derived secret. */
  async forgetProfile(profile: ConnectionProfile) {
    if (this.profile?.id === profile.id) {
      if (this.owner && !this.owner.openLab && (this.owner.sessionState || this.owner.sessionUnconfirmed)) {
        try { await this.owner.logout(); } catch { /* local removal proceeds */ }
      }
      this.disconnect();
    }
    const keys = sessionKeys(profile);
    for (const k of [keys.owner, keys.pendingRevoke, keys.local]) await this.secrets.delete(k);
  }
  disconnect() {
    this.serial++;
    this.client?.close();
    this.owner?.close();
    this.client = undefined;
    this.owner = undefined;
    this.profile = undefined;
    this.identity = undefined;
    this.contexts.clear();
    this.changed.fire();
  }
  dispose() {
    this.disconnect();
    this.changed.dispose();
  }
}
