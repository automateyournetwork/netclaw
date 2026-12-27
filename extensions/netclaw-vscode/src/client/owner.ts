import { borderVersionGate, ClientOutdatedError } from "./version";
import { createHash, randomUUID } from "node:crypto";
import type { Runtime, Json } from "./hud";
import { edgeProfile, edgeRouteAllowed } from "./edge";
import { ClusterBinding, verifyClusterRuntime, clusterReferencesKey, clusterReviewMatches, clusterCanAdmit, clusterCanDecide, clusterError, verifyFederatedOperation } from "./cluster";

const { deviceLogin, ssoProviders, startedAtNotice } = require("../../../../scripts/lib/sso-device.mjs") as {
  ssoProviders(value: Json): { id: string; label: string }[];
  startedAtNotice(startedAt?: string): string;
  deviceLogin(options: {
    origin: string; provider: string; client: string; signal: AbortSignal; renew?: boolean;
    present(grant: DeviceGrant): Promise<void>;
    request(path: string, body: Json, signal: AbortSignal): Promise<Json>
  }): Promise<Json>
};
/** Spec 209 FR-028: `startedAt` (UTC, from the Border) is shown so the person can compare it with the approval page. */
export type DeviceGrant = { verificationUri: string; userCode: string; startedAt?: string };
export { startedAtNotice };
const ssoRoutes = ["/api/hud/sso/providers", "/api/hud/sso/device", "/api/hud/sso/token", "/api/hud/sso/link"];

export const ownerIdentifier = (v: unknown): v is string => typeof v === "string" && /^[A-Za-z0-9_.:-]{1,200}$/.test(v);
export const installationIdentifier = (v: unknown): v is string => typeof v === "string" && /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(v);
const object = (v: any): v is Json => v !== null && typeof v === "object" && !Array.isArray(v);
const token = (v: unknown): v is string => typeof v === "string" && /^[A-Za-z0-9_-]{43}$/.test(v);
export function ownerCanonical(value: unknown, depth = 0): string {
  if (depth > 32) throw Error("Protected JSON exceeds its depth limit.");
  if (value === null || typeof value === "boolean" || typeof value === "string" || typeof value === "number" && Number.isSafeInteger(value)) return JSON.stringify(value);
  if (Array.isArray(value) && value.length <= 10000) return "[" + value.map(v => ownerCanonical(v, depth + 1)).join(",") + "]";
  if (object(value) && Object.keys(value).length <= 10000 && Object.keys(value).every(k => /^[\x00-\x7f]{0,200}$/.test(k))) return "{" + Object.keys(value).sort().map(k => JSON.stringify(k) + ":" + ownerCanonical(value[k], depth + 1)).join(",") + "}";
  throw Error("Protected JSON is invalid.");
}
export function ownerOrigin(value: string): string {
  let u: URL;
  try { u = new URL(value); } catch { throw Error("Enter the Border's canonical HTTPS origin."); }
  if (u.protocol !== "https:" || u.username || u.password || value !== u.origin || !u.hostname || /[\s\\]/.test(value))
    throw Error("Use a canonical HTTPS origin without a path, credentials, query or fragment.");
  return u.origin;
}
/** The URL input may include the ordinary root slash; stored origins stay exact. */
export function cloudInputOrigin(value: string): string { return ownerOrigin(value.endsWith("/") ? value.slice(0, -1) : value); }
export type OwnerSession = { resource_authorization?: true; sso_provider?: string; reference_subject?: string; authenticated: true; installation_id: string; principal: Json; expires_ms: number };
export type LabAccess = { mode: "open-lab"; principal: Json };
export function labAccess(value: unknown): LabAccess {
  const a = value as Json, p = a?.principal;
  if (!object(a) || a.mode !== "open-lab" || !object(p) || p.issuer !== "open-lab" ||
    !installationIdentifier(p.subject) || p.display_name !== "Unauthenticated lab operator" ||
    ownerCanonical(p.roles) !== '["lab-operator"]' || Object.keys(p).sort().join(",") !== "display_name,issuer,roles,subject")
    throw Error("The Border did not advertise valid open-lab access.");
  return { mode: "open-lab", principal: p };
}
export function namedGroup(r: Json): boolean {
  return r.access?.mode === "named-local" && Object.keys(r.access).length === 1 && r.cluster?.manifest?.manifest?.identity_policy === "named-local-v1";
}
export function identityAdministration(r?: Json): boolean {
  const capability = r?.capabilities?.identityAdministration;
  return !!r && (namedGroup(r) || !r.cluster && r.access === undefined) && r.kind === "openclaw" && r.role === "border" &&
    r.capabilities?.protectedProfile === true && r.capabilities?.protectedProduction === true &&
    object(capability) && Object.keys(capability).length === 1 && capability.schema === 1;
}
export const cloudAccessMode = (r: Json) => identityAdministration(r) || namedGroup(r) ? "named-local" : r.access?.mode;
export type AccountSummary = {name:string;subject:string;display_name:string;admin:boolean;disabled:boolean};
export type AccountChange =
  | {action:"add";name:string;display:string;admin:boolean;password:string}
  | {action:"update";name:string;display:string;admin:boolean;current_password?:string}
  | {action:"enable"|"disable"|"revoke";name:string}
  | {action:"reset-password";name:string;password:string}
  | {action:"link"|"unlink";name:string;issuer:string;subject:string}
  | {action:"change-password";current_password:string;password:string};
export function cloudExecutionMode(r: Json): "ordinary" | "protected" {
  const keys = ["protectedProfile", "protectedOperations", "protectedProduction"], capabilities = r.capabilities || {}, external = capabilities.externalFederation;
  if (external === undefined && namedGroup(r) && capabilities.protectedProfile === true && capabilities.protectedOperations === false && capabilities.protectedProduction === true) return "protected";
  if (external === undefined && keys.every(k => capabilities[k] === true)) return "protected";
  if (object(external) && Object.keys(external).sort().join(",") === "execution,peerChat,schema" && external.schema === 1 && external.execution === "ordinary" && external.peerChat === true && keys.every(k => !Object.hasOwn(capabilities, k)) && capabilities.remoteHud?.schema === 1) return "ordinary";
  throw Error("The expected cloud Border execution mode is unavailable or inconsistent.");
}
function cloudRuntime(r: Json, expectedId: string) {
  if (r.installationId !== expectedId || r.kind !== "openclaw" || r.role !== "border")
    throw Error("The endpoint is not the expected cloud Border. Review its identity and capabilities.");
  cloudExecutionMode(r);
}
/** First connection pins the identity advertised by this exact trusted HTTPS origin. */
export async function discoverCloudBorder(origin: string, clusterPin?: Json): Promise<Runtime> {
  const base = ownerOrigin(origin), controller = new AbortController(), timer = setTimeout(() => controller.abort(), 35000);
  // Which check failed, for the error message only (never a value from the response).
  let stage = "reach the address", seen: Json | undefined;
  try {
    const response = await fetch(base + "/api/runtime", { method: "GET", headers: { Accept: "application/json" }, redirect: "error", cache: "no-store", signal: controller.signal });
    stage = "read /api/runtime (HTTP 200, JSON, no cookie)";
    if (!response.ok || !response.headers.get("content-type")?.includes("application/json") || response.headers.getSetCookie().length) throw Error();
    const reader = response.body?.getReader(); if (!reader) throw Error();
    const chunks: Uint8Array[] = []; let bytes = 0;
    while (true) { const { done, value } = await reader.read(); if (done) break; bytes += value.length; if (bytes > 4 * 1024 * 1024) { await reader.cancel(); throw Error(); } chunks.push(value); }
    const r = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    stage = "installation identifier";
    if (!object(r) || !installationIdentifier(r.installationId)) throw Error();
    seen = r;
    stage = "NetClaw version";
    borderVersionGate(r);
    stage = "Border role and execution mode (role \"border\", kind \"openclaw\")";
    cloudRuntime(r, r.installationId);
    stage = "access mode (open-lab or named accounts)";
    if (cloudAccessMode(r) !== "named-local") labAccess(r.access);
    stage = "cluster identity";
    if (r.cluster) await verifyClusterRuntime(r, { origin: base, ...(clusterPin ? {pin:clusterPin} : {acceptedAnchor:r.cluster.anchor_key_id}) });
    else if (clusterPin) throw Error("Cluster discovery missing");
    return r as Runtime;
  } catch (error) {
    if (error instanceof ClientOutdatedError) throw error;
    // Only the name of the failed check and, for an Edge-style document, a likely cause: no value from the response is repeated.
    const edgeLike = seen && seen.kind === "openclaw" && seen.role === undefined && typeof seen.label === "string" && /edge/i.test(seen.label);
    throw new OwnerError("This HTTPS address did not advertise an verified cloud Border. Check the address and server mode. Failed check: " + stage + "." +
      (edgeLike ? " Likely cause: this looks like a NetClaw Edge Border that does not yet serve the VS Code profile (it answered without role \"border\"). Update the Edge, or use its /edge and /chat pages in a browser." : ""));
  }
  finally { clearTimeout(timer); }
}
export class OwnerError extends Error {
  constructor(message: string, readonly status = 0, readonly notSubmitted = false) { super(message); }
}

/** Only the existing protected owner API; no generic HTTP, model or admin API. */
export type PendingRevoke = { cookie: string; expires_ms: number };
export type LogoutResult = { revoked: true } | { revoked: false; pending: PendingRevoke };
const PENDING_REVOKE_FALLBACK_MS = 12 * 60 * 60_000;
export const transientOwnerError = (error: unknown) =>
  error instanceof OwnerError && (error.status === 0 || error.status === 429 || error.status >= 500);
export function pendingRevoke(value: unknown): PendingRevoke | undefined {
  try {
    const v = typeof value === "string" ? JSON.parse(value) : undefined;
    return object(v) && Object.keys(v).sort().join(",") === "cookie,expires_ms" && typeof v.cookie === "string" &&
      Number.isSafeInteger(v.expires_ms) ? { cookie: v.cookie, expires_ms: v.expires_ms } : undefined;
  } catch { return undefined; }
}
/** "Signed in as X · Operator · via Entra" for the status bar and tree (spec 209 CLI-10). */
export function sessionLabel(session: OwnerSession | undefined) {
  if (!session) return undefined;
  // Border-supplied text: no control characters, and no `$(icon)` markup in the status bar.
  const clean = (v: unknown) => String(v).replace(/[\u0000-\u001f\u007f-\u009f]/g, "").replace(/\$\(/g, "$ (").slice(0, 80);
  const role = session.principal.roles[0] === "owner" ? "Administrator" : "Operator";
  return `${clean(session.principal.display_name)} · ${role}${session.sso_provider ? " · via " + clean(session.sso_provider) : ""}`;
}
export class OwnerClient {
  readonly base: string;
  readonly cookieName: string;
  runtime?: Runtime;
  cluster?: ClusterBinding;
  get referenceKey() { return this.cluster && this.principal ? clusterReferencesKey(this.cluster.descriptor, this.principal) : ownerReferencesKey(this.base, this.expectedId + (this.sessionState?.reference_subject ? "|local|" + this.sessionState.reference_subject : "")); }
  reviewMatches(review: Json) { return this.cluster ? clusterReviewMatches(this.cluster.descriptor, review, this.principal) && (review.cluster?.cluster_id !== this.cluster.descriptor.cluster_id || this.reviewPrincipalMatches(review.principal)) : review?.border?.installation_id === this.expectedId; }
  operationPrincipalMatches(op: Json) { return op?.remote ? Boolean(this.cluster) && this.reviewMatches(op.review) : this.reviewPrincipalMatches(op.review?.principal); }
  canDecide(operation: Json) { return clusterCanDecide(this.cluster?.descriptor, operation); }
  sessionState?: OwnerSession;
  access?: LabAccess;
  get openLab() { return this.access?.mode === "open-lab"; }
  get principal(): Json | undefined { return this.access?.principal || this.sessionState?.principal; }
  get operationsReady() { return this.runtime?.capabilities?.protectedOperations === true && Boolean(this.access || this.sessionState); }
  reviewPrincipalMatches(principal: unknown) { return Boolean(this.principal) && ownerCanonical(principal) === ownerCanonical(this.principal); }
  private cookie = "";
  private csrf = "";
  private closed = false;
  readonly workspaceDrafts = new Map<string,{ command: Json; current:()=>void }>();
  private pending = new Set<AbortController>();
  private current() { if (this.closed) throw new OwnerError("Cloud connection closed. Recover the same operation after reconnecting."); }
  assertOpen() { this.current(); }
  constructor(origin: string, readonly expectedId: string, private saveCookie: (value: string) => Promise<void> = async () => {}, private sessionLost: () => void = () => {}, private requiredAccess?: "open-lab" | "named-local", cluster?: ClusterBinding, private saveCluster: (value: ClusterBinding) => Promise<void> = async () => {}) {
    this.cluster = cluster;
    this.base = ownerOrigin(origin);
    if (!installationIdentifier(expectedId)) throw Error("Supply the expected Border installation UUID from its operator.");
    this.cookieName = "__Host-nc_owner_" + expectedId;
  }
  restoreCookie(value: string) {
    this.current();
    if (this.openLab || this.requiredAccess === "open-lab") throw Error("Open-lab connections do not use a saved session.");
    if (value && (value.split("=").length !== 2 || value.split("=")[0] !== this.cookieName || !token(value.split("=")[1])))
      throw Error("The saved owner session does not match this Border.");
    this.cookie = value;
  }
  private async forget() {
    const hadSession = Boolean(this.cookie || this.sessionState);
    this.workspaceDrafts.clear(); this.cookie = ""; this.csrf = ""; this.sessionState = undefined;
    this.sessionLost(); if (hadSession) await this.saveCookie("");
  }
  async connect(): Promise<Runtime> {
    const r = await this.request("/api/runtime");
    this.current();
    try {
      borderVersionGate(r);
      cloudRuntime(r, this.expectedId);
      if (r.cluster || this.cluster) {
        if (!this.cluster) throw Error("Explicitly trust the cluster enrollment anchor in a new connection before proceeding.");
        const binding = await verifyClusterRuntime(r, {pin:this.cluster.pin,origin:this.base});
        await this.saveCluster(binding); this.current(); this.cluster = binding;
      }
      if (this.runtime && cloudExecutionMode(this.runtime) !== cloudExecutionMode(r)) throw Error("The cloud Border execution mode changed. Review a new connection.");
      if (this.requiredAccess && cloudAccessMode(r) !== this.requiredAccess || this.runtime && cloudAccessMode(this.runtime) !== cloudAccessMode(r)) throw Error(this.openLab || this.requiredAccess === "open-lab" ? "The Border’s open-lab access changed." : "The Border access mode changed.");
      if (cloudAccessMode(r) === "named-local") {
        this.access = undefined;
      } else if (r.access !== undefined) {
        this.access = labAccess(r.access);
        this.cookie = ""; this.csrf = ""; this.sessionState = undefined;
      } else if (this.openLab || this.requiredAccess === "open-lab") throw Error("The Border's open-lab access changed. Reconnect only after checking its server mode.");
    } catch (error) { await this.forget(); this.close(); throw error; }
    this.runtime = r as Runtime;
    return this.runtime;
  }
  private acceptSession(value: Json): OwnerSession {
    this.current();
    const p = value.principal;
    if (value.authenticated !== true || value.installation_id !== this.expectedId || !token(value.csrf_token) ||
      !Number.isSafeInteger(value.expires_ms) || value.expires_ms <= Date.now() || !object(p) || p.issuer !== "local" ||
      Object.keys(p).sort().join(",") !== "display_name,issuer,roles,subject" ||
      !ownerIdentifier(p.subject) || typeof p.display_name !== "string" || p.display_name.length > 200 ||
      !Array.isArray(p.roles) || p.roles.length !== 1 || !["owner", "operator"].includes(p.roles[0]))
      throw Error("The Border did not return a valid unexpired owner session.");
    if ("reference_subject" in value && value.reference_subject !== p.subject) throw Error("The Border returned an invalid history identity.");
    this.csrf = value.csrf_token;
    this.sessionState = { ...(value.resource_authorization === true ? {resource_authorization:true} : {}), ...(typeof value.sso_provider === "string" ? {sso_provider:value.sso_provider} : {}), ...(value.reference_subject ? {reference_subject:p.subject} : {}), authenticated: true, installation_id: this.expectedId, principal: p, expires_ms: value.expires_ms };
    return this.sessionState;
  }
  async inspectSession(): Promise<OwnerSession> {
    await this.connect();
    this.current();
    if (this.openLab) throw Error("This lab Border does not use sign-in.");
    // Spec 209 CLI-01: a timeout, dropped socket or 5xx keeps the saved session; only a refusal ends it.
    try { return this.acceptSession(await this.request("/api/hud/owner/session")); }
    catch (error) { if (!transientOwnerError(error)) await this.forget(); throw error; }
  }
  /** A saved session that the Border has not yet confirmed (the last check failed transiently). */
  get sessionUnconfirmed() { return Boolean(this.cookie) && !this.sessionState && !this.openLab; }
  async login(ticket: string, username?: string): Promise<OwnerSession> {
    if (username === undefined && !token(ticket)) throw Error("Enter the one-use owner ticket supplied by the Border operator.");
    await this.connect();
    this.current();
    if (this.openLab) throw Error("This lab Border does not use sign-in.");
    try {
      if (this.runtime && cloudAccessMode(this.runtime) === "named-local" && !username) throw Error("Sign in with a named group account.");
      const value = await this.request("/api/hud/owner/session", "POST", username === undefined ? { ticket } : { username, password: ticket }, true);
      if (!this.cookie) throw Error("No owner session was established.");
      return this.acceptSession(value);
    } catch (error) { await this.forget(); throw error; }
  }
  get ssoAvailable() { return identityAdministration(this.runtime) && this.runtime?.capabilities.sso?.schema === 1; }
  async signInProviders() {
    await this.connect();
    if (!this.ssoAvailable) throw new OwnerError("Single sign-on is unavailable on this Border.");
    return ssoProviders(await this.request("/api/hud/sso/providers"));
  }
  async signInDevice(provider: string, present: (grant: DeviceGrant) => Promise<void>, signal: AbortSignal, renew = false) {
    const previous = this.sessionState, oldCookie = this.cookie;
    if (!this.ssoAvailable || (renew ? !previous || previous.sso_provider !== provider : !!previous)) throw new OwnerError("Start SSO from a signed-out Border connection.");
    try {
      const value = await deviceLogin({ origin: this.base, provider, client: "editor", present, signal, renew,
        request: (path, body, abort) => this.request(path, "POST", body, !body.renew, abort) });
      signal.throwIfAborted();
      if (renew && previous?.principal.subject !== value.principal?.subject) throw new OwnerError("The authenticated account changed.");
      if (!this.cookie || !value.reference_subject || value.reference_subject !== value.principal?.subject) throw new OwnerError("No named Border session was established.");
      return this.acceptSession(value);
    } catch (error) { if (!renew || this.cookie !== oldCookie) await this.forget(); throw error; }
  }
  /**
   * Spec 209 CLI-08: always signs out locally. `revoked` says whether the Border confirmed the
   * server session ended; when it did not, the caller keeps `pending` to retry on the next connect.
   * The CSRF token is never returned or persisted: a retry re-reads it from the session.
   */
  async logout(): Promise<LogoutResult> {
    this.current();
    if (this.openLab) throw Error("This lab Border does not use sign-in.");
    const cookie = this.cookie;
    let expires = this.sessionState?.expires_ms;
    try {
      if (!cookie) return { revoked: true };
      if (!this.sessionState) expires = (await this.inspectSession()).expires_ms;
      await this.request("/api/hud/owner/session", "DELETE", {});
      return { revoked: true };
    } catch (error) {
      if (error instanceof OwnerError && error.status === 401) return { revoked: true };
      return { revoked: false, pending: { cookie, expires_ms: expires ?? Date.now() + PENDING_REVOKE_FALLBACK_MS } };
    } finally { await this.forget(); }
  }
  /** Retry a pending server-side revocation. Use a dedicated client whose saveCookie does nothing. */
  async revokeSaved(cookie: string): Promise<boolean> {
    try {
      this.restoreCookie(cookie);
      await this.inspectSession();
      await this.request("/api/hud/owner/session", "DELETE", {});
      return true;
    } catch (error) {
      return error instanceof OwnerError && error.status === 401;
    } finally { this.close(); }
  }
  get accountAccess() { return identityAdministration(this.runtime) && !!this.sessionState && !this.openLab; }
  get resourceAccess() {
    const cap = this.runtime?.capabilities?.resourceAuthorization;
    // Spec 209 BDR-29: current Borders report this in the authenticated session; older ones advertised it publicly.
    const advertised = object(cap) && Object.keys(cap).length === 1 && cap.schema === 1;
    return this.accountAccess && (advertised || this.sessionState?.resource_authorization === true) &&
      this.principal?.issuer === "local";
  }
  resourceSession() {
    const cookie = this.cookie, subject = this.principal?.subject;
    if (!this.resourceAccess || !cookie || !subject) throw new OwnerError("Named resource access is unavailable.");
    const current = () => {
      this.current();
      if (this.cookie !== cookie || !this.resourceAccess || this.principal?.subject !== subject) throw new OwnerError("Border session changed.");
    };
    return {subject, current, call: async (command: Json) => {
      current();
      const result = await this.request("/api/hud/operator/access", "POST", command);
      current();
      return result;
    }};
  }
  get workspaceAccess() { return this.accountAccess && this.runtime?.capabilities?.privateWorkspace?.schema === 1; }
  workspaceSession() {
    const cookie = this.cookie, subject = this.principal?.subject;
    if (!this.workspaceAccess || !cookie || !subject) throw new OwnerError("Sign in to a Border with a private workspace.");
    return {
      subject,
      current: () => {
        this.current();
        if (!this.workspaceAccess || this.cookie !== cookie || this.principal?.subject !== subject) throw new OwnerError("Workspace session changed.");
      }
    };
  }
  async workspace(scope: ReturnType<OwnerClient["workspaceSession"]>, command?: Json): Promise<Json> {
    scope.current();
    const result = await this.request("/api/hud/workspace", command ? "POST" : "GET", command);
    scope.current();
    return result;
  }
  private async requireAccount(subject: string, admin: boolean) {
    if (!this.accountAccess) throw Error("Sign in to a named Border account.");
    const state = await this.inspectSession();
    if (!this.accountAccess || state.principal.subject !== subject || admin && state.principal.roles[0] !== "owner") throw Error("The current account cannot perform this action.");
  }
  async listAccounts(subject: string): Promise<AccountSummary[]> {
    await this.requireAccount(subject,true);
    const data = await this.request("/api/hud/owner/accounts");
    const accounts = data.accounts;
    if (!Array.isArray(accounts) || accounts.length > 256 || accounts.some(a => !object(a) || Object.keys(a).sort().join(",") !== "admin,disabled,display_name,name,subject" ||
      typeof a.name !== "string" || !/^[a-z][a-z0-9._-]{0,63}$/.test(a.name) || !ownerIdentifier(a.subject) ||
      typeof a.display_name !== "string" || a.display_name.length > 200 || typeof a.admin !== "boolean" || typeof a.disabled !== "boolean"))
      throw new OwnerError("The Border returned an invalid account list.");
    return accounts;
  }
  async changeAccount(subject: string, change: AccountChange, targetSubject?: string) {
    await this.requireAccount(subject, change.action !== "change-password");
    const linking = change.action === "link" || change.action === "unlink";
    if (linking && !this.ssoAvailable) throw new OwnerError("Single sign-on is unavailable on this Border.");
    const data = await this.request(linking ? "/api/hud/sso/link" : "/api/hud/owner/accounts","POST",change);
    if (data.updated !== true) throw new OwnerError("The account change was not confirmed. Inspect the account before retrying.");
    if (change.action === "change-password" || targetSubject === subject && change.action !== "enable") await this.forget();
  }
  async inspectAccess() { if (this.openLab || this.requiredAccess === "open-lab") await this.connect(); else { await this.connect(); if (!this.openLab) await this.inspectSession(); } }
  async catalog(): Promise<Json> { await this.inspectAccess(); return this.request("/api/hud/operations/catalog"); }
  async prepare(body: Json): Promise<Json> { await this.inspectAccess(); return this.request("/api/hud/operations", "POST", body); }
  async prepareCombined(body: Json): Promise<Json> { await this.inspectAccess(); return this.request("/api/hud/operations/combined", "POST", body); }
  async combinedStatus(ref: {client_nonce: string; parent_id?: string}): Promise<Json> {
    if (!ownerIdentifier(ref.client_nonce) || ref.parent_id !== undefined && !ownerIdentifier(ref.parent_id)) throw Error("Combined reference is invalid.");
    await this.inspectAccess();
    return this.request(ref.parent_id ? "/api/hud/operations/combined/" + ref.parent_id : "/api/hud/operations/combined?client_nonce=" + encodeURIComponent(ref.client_nonce));
  }
  async cancelCombined(id: string): Promise<Json> { if (!ownerIdentifier(id)) throw Error("Combined reference is invalid."); await this.inspectAccess(); return this.request("/api/hud/operations/combined/" + id + "/cancel", "POST", {}); }
  async status(ref: OperationReference): Promise<Json> {
    validReference(ref); await this.inspectAccess();
    return this.request(ref.operation_id ? "/api/hud/operations/" + ref.operation_id : "/api/hud/operations?client_nonce=" + encodeURIComponent(ref.client_nonce));
  }
  async decision(id: string, revision: number, digest: string, decision: "approve" | "deny", expiresAt: number): Promise<Json> {
    if (!ownerIdentifier(id) || !Number.isSafeInteger(revision) || revision < 0 || !/^[a-f0-9]{64}$/.test(digest) || !["approve", "deny"].includes(decision)) throw Error("The exact operation review is unavailable.");
    await this.inspectAccess();
    if (decision === "approve" && (!Number.isSafeInteger(expiresAt) || expiresAt <= Date.now())) throw Error("This review expired before submission. No approval was sent; recover the same operation.");
    return this.request("/api/hud/operations/" + id + "/decision", "POST", { revision, review_digest: digest, decision });
  }
  async reconcile(id: string): Promise<Json> {
    if (!ownerIdentifier(id)) throw Error("Operation identity is unavailable.");
    await this.inspectAccess(); return this.request("/api/hud/operations/" + id + "/reconcile", "POST", {});
  }
  /** Edge profile only: the CatClaw read routes and the chat routes of an Edge Border (see client/edge.ts). Refuses every other route. */
  async edgeRequest(route: string, method = "GET", body?: Json, extra?: Record<string, string>, timeoutMs = 35000): Promise<Json> {
    if (!edgeProfile(this.runtime)) throw new OwnerError("This is not an Edge Border.");
    if (!edgeRouteAllowed(method, route)) throw new OwnerError("This Edge route is not part of the VS Code profile.");
    if (!this.sessionState) await this.inspectAccess();
    return this.request(route, method, body, false, undefined, extra, timeoutMs);
  }
  private async request(route: string, method = "GET", body?: Json, bootstrap = false, abort?: AbortSignal, extra?: Record<string, string>, timeoutMs = 35000): Promise<Json> {
    this.current();
    abort?.throwIfAborted();
    const sso = this.ssoAvailable && ssoRoutes.includes(route);
    const startCookie = this.cookie;
    const workspace = route === "/api/hud/workspace" && this.workspaceAccess;
    const resource = route === "/api/hud/operator/access" && this.resourceAccess;
    if (this.runtime && namedGroup(this.runtime) && !resource && !workspace && !sso && !["/api/runtime", "/api/hud/owner/session", "/api/hud/owner/accounts"].includes(route)) throw new OwnerError("This group connection supports account access only.");
    if (this.cluster && route.includes("/operations/combined")) throw new OwnerError("Combined operations are unavailable for this HA cluster.");
    if (this.cluster && !resource && !workspace && !sso && !route.startsWith("/api/hud/owner/") && method !== "GET" && !route.endsWith("/reconcile") && !clusterCanAdmit(this.cluster.descriptor)) throw new OwnerError("Quorum or execution authority is unavailable. Recover the same operation; nothing was sent.");
    const controller = new AbortController(); this.pending.add(controller);
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const headers: Record<string, string> = { Accept: "application/json", "X-NetClaw-Installation": this.expectedId };
      if (this.cluster) { headers["X-NetClaw-Cluster-ID"] = this.cluster.pin.cluster_id; headers["X-NetClaw-Cluster-Generation"] = this.cluster.pin.generation; }
      if (!this.openLab && this.cookie && (!sso || route === "/api/hud/sso/link" || route === "/api/hud/sso/device" && body?.renew === true) && route !== "/api/runtime") headers.Cookie = this.cookie;
      if (workspace) headers["X-NetClaw-CSRF"] = this.csrf;
      if (extra) Object.assign(headers, extra);
      if (method !== "GET") {
        headers.Origin = this.base; headers["Content-Type"] = "application/json";
        if (bootstrap) headers["X-NetClaw-Owner-Bootstrap"] = "1";
        else if (!this.openLab) headers["X-NetClaw-CSRF"] = this.csrf;
      }
      const response = await fetch(this.base + route, { method, headers, redirect: "error", cache: "no-store", signal: abort ? AbortSignal.any([controller.signal, abort]) : controller.signal,
        ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
      this.current();
      if (!response.headers.get("content-type")?.includes("application/json")) throw Error("Invalid response");
      const reader = response.body?.getReader(); if (!reader) throw Error("Empty response");
      const chunks: Uint8Array[] = []; let bytes = 0;
      while (true) {
        const { done, value } = await reader.read(); if (done) break;
        this.current();
        bytes += value.length;
        if (bytes > 4 * 1024 * 1024) { await reader.cancel(); throw Error("Oversized response"); }
        chunks.push(value);
      }
      const data = JSON.parse(Buffer.concat(chunks).toString("utf8"));
      this.current();
      if ((workspace || resource) && startCookie !== this.cookie) throw new OwnerError("Workspace session changed.");
      if (!object(data)) throw Error("Invalid response");
      abort?.throwIfAborted();
      if (!response.ok) {
        if (route === "/api/hud/sso/token" && response.status === 400 && ["authorization_pending", "slow_down"].includes(data.code)) {
          throw Object.assign(new OwnerError("Waiting for browser authorization.", 400), {code: data.code});
        }
        if (response.status === 401 || response.status === 409 && data.code === "installation_changed") await this.forget();
        if (route === "/api/hud/owner/accounts") {
          const reasons: Record<string,string> = {last_administrator:"Keep at least one enabled administrator.",credential_self_service_required:"This administrator credential or role can only be changed by its holder.",account_already_exists:"That username already exists.",current_password_required:"Enter your current password.",administrator_required:"An administrator session is required.",invalid_credential:"The Border refused the supplied credential.",account_not_found:"The selected account could not be found."};
          const reason = Object.hasOwn(reasons,data.code) ? reasons[data.code] : undefined;
          if (reason) throw new OwnerError(reason,response.status);
        }
        const notSubmitted = (workspace || ["/api/hud/operations", "/api/hud/operations/combined"].includes(route)) && method === "POST" && data.admission === "not_submitted";
        if (workspace && data.code === "workspace_revision_changed") throw new OwnerError("This item has changed. Reopen it before editing again.", response.status, notSubmitted);
        // Spec 209: named mode refuses the legacy path; open-lab execution is opt-in.
        const refused: Record<string,string> = {named_review_required:"Named access is on for this Border. Use Named access (R17) reviews.",open_lab_execution_disabled:"This lab Border does not run protected operations.",open_lab_tool_refused:"This lab Border runs only read-only operations."};
        if (Object.hasOwn(refused, data.code)) throw new OwnerError(refused[data.code]!, response.status, notSubmitted);
        throw new OwnerError(clusterError(data.code) || (response.status === 401 ? (this.openLab ? "The lab Border refused this request. Check its server mode and recover the same operation." : "Owner session expired or was revoked. Sign in again to recover existing work.") :
          response.status === 409 && data.code === "installation_changed" ? "Border identity changed. Disconnect and review the destination." :
          notSubmitted ? "The review was rejected before submission. Nothing executed." :
          `The Border refused this request (HTTP ${response.status}). Check the same operation before continuing; nothing was resent.`), response.status, notSubmitted);
      }
      const cookies = response.headers.getSetCookie();
      if (route === "/api/hud/sso/token" && cookies.length !== 1) throw new OwnerError("Invalid Border session cookie.");
      if (cookies.length) {
        if (this.openLab) throw Error("Unexpected open-lab cookie");
        if (!(route === "/api/hud/owner/session" && ["POST", "DELETE"].includes(method) || sso && route === "/api/hud/sso/token" && method === "POST") || cookies.length !== 1) throw Error("Unexpected cookie");
        const pair = cookies[0]!.split(";")[0]!;
        const attrs = cookies[0]!.split(";").slice(1).map(v => v.trim().toLowerCase());
        if (!attrs.includes("secure") || !attrs.includes("httponly") || !attrs.includes("path=/") || !attrs.includes("samesite=strict") || attrs.some(v => v.startsWith("domain="))) throw Error("Invalid cookie scope");
        if (method === "DELETE" && pair === this.cookieName + "=") this.cookie = "";
        else this.restoreCookie(pair);
        await this.saveCookie(this.cookie);
        this.current();
      }
      this.current();
      if (data.remote) await verifyFederatedOperation(this.cluster?.descriptor, data, this.principal);
      return data;
    } catch (error) {
      if (error instanceof OwnerError) throw error;
      // Never repeat a mutation or include URL, ticket, cookie, response or socket errors.
      throw new OwnerError("The Border response was not confirmed. Check its HTTPS identity and the same operation's status; nothing was resent.");
    } finally { clearTimeout(timer); this.pending.delete(controller); }
  }
  close() { this.workspaceDrafts.clear(); this.closed = true; this.csrf = ""; this.cookie = ""; this.runtime = undefined; this.sessionState = undefined; this.access = undefined; for (const c of this.pending) c.abort(); this.pending.clear(); this.sessionLost(); }
}

export type OperationReference = { client_nonce: string; operation_id?: string; decision_sent?: true; not_submitted?: true };
export type OwnerStorage = { get<T>(key: string, fallback: T): T; update<T>(key: string, value: T): Promise<void> };
// Shared host-local mutation queue: endpoint movement and both operation clients
// use the same store. A pending decision finishes/aborts before references move.
const stateQueues = new WeakMap<object, Promise<unknown>>();
export async function withOwnerState<T>(storage: OwnerStorage, work: () => Promise<T>): Promise<T> {
  const previous = stateQueues.get(storage) || Promise.resolve();
  const next = previous.catch(() => {}).then(work);
  stateQueues.set(storage, next);
  try { return await next; } finally { if (stateQueues.get(storage) === next) stateQueues.delete(storage); }
}

const validReference = (r: OperationReference) => {
  if (!object(r) || !ownerIdentifier(r.client_nonce) || r.operation_id !== undefined && !ownerIdentifier(r.operation_id) ||
    r.decision_sent !== undefined && (r.decision_sent !== true || !r.operation_id) ||
    r.not_submitted !== undefined && (r.not_submitted !== true || r.operation_id !== undefined || r.decision_sent !== undefined) ||
    Object.keys(r).some(k => !["client_nonce", "operation_id", "decision_sent", "not_submitted"].includes(k))) throw Error("Retained operation identity is invalid. Preserve it for recovery.");
};
export function catalogChoices(catalog: Json): Json[] {
  if (!ownerIdentifier(catalog.revision) && !Number.isSafeInteger(catalog.revision) || !Array.isArray(catalog.members) || catalog.members.length > 100) throw Error("The protected catalog is unavailable.");
  const choices: Json[] = [];
  for (const row of catalog.members) {
    if (!object(row.member) || typeof row.member.member_id !== "string" || row.member.member_id.length > 200 || !Array.isArray(row.tools) || !Array.isArray(row.model_profiles)) throw Error("The protected catalog is invalid.");
    for (const model of row.model_profiles) for (const tool of row.tools) {
      if (!ownerIdentifier(model.profile_id) || !ownerIdentifier(tool.tool) || !object(tool.arguments) || Buffer.byteLength(JSON.stringify(tool.arguments)) > 65536) throw Error("The protected catalog is invalid.");
      choices.push({ catalog_revision: catalog.revision, member_id: row.member.member_id, model_profile_id: model.profile_id, tool: tool.tool, arguments: tool.arguments });
      if (choices.length > 1000) throw Error("The protected catalog exceeds the selection limit.");
    }
  }
  return choices;
}
export function reviewText(op: Json): string {
  if (!ownerIdentifier(op.operation_id) || !ownerIdentifier(op.client_nonce) || !Number.isSafeInteger(op.revision) || op.revision < 0 || !/^[a-f0-9]{64}$/.test(op.review_digest) || !object(op.review) ||
    !["principal", "border", "member", "model_profile", "tool_call", "limits"].every(k => object(op.review[k])) || !Object.hasOwn(op.review, "change_request_ref") ||
    createHash("sha256").update(ownerCanonical(op.review)).digest("hex") !== op.review_digest) throw Error("The complete immutable review is unavailable or its digest changed.");
  return JSON.stringify({ operation_id: op.operation_id, revision: op.revision, review_digest: op.review_digest, review: op.review }, null, 2);
}
export const unexpiredReview = (op: Json) => Number.isSafeInteger(op.review?.limits?.expires_at_ms) && op.review.limits.expires_at_ms > Date.now();

export const ownerReferencesKey = (origin: string, installation: string) => "owner-operations." + createHash("sha256").update(origin + "|" + installation).digest("hex");
export function mergedOwnerReferences(previous: OperationReference[], incoming: OperationReference[]): OperationReference[] {
  const validate = (rows: OperationReference[]) => {
    if (!Array.isArray(rows) || rows.length > 32) throw Error("Retained operation references are invalid.");
    rows.forEach(validReference);
    if (new Set(rows.map(r => r.client_nonce)).size !== rows.length || new Set(rows.filter(r => r.operation_id).map(r => r.operation_id)).size !== rows.filter(r => r.operation_id).length) throw Error("Retained operation references conflict.");
  };
  validate(previous); validate(incoming); const result = structuredClone(previous);
  for (const ref of incoming) {
    const old = result.find(r => r.client_nonce === ref.client_nonce);
    if (old && (old.operation_id && ref.operation_id && old.operation_id !== ref.operation_id || old.not_submitted && ref.operation_id || ref.not_submitted && old.operation_id)) throw Error("Retained operation references conflict.");
    if (old) Object.assign(old, ref, { ...(old.operation_id ? { operation_id: old.operation_id } : {}), ...(old.decision_sent || ref.decision_sent ? { decision_sent: true } : {}) });
    else result.push(structuredClone(ref));
  }
  validate(result); return result;
}

/** Durable identifiers only. A sent-decision bit prevents replay after a lost reply/restart. */
export class OwnerOperations {
  private busy = false;
  private get key() { return this.client.referenceKey; }
  constructor(readonly client: OwnerClient, private storage: OwnerStorage) {}
  references(): OperationReference[] {
    const rows = this.storage.get<OperationReference[]>(this.key, []);
    if (!Array.isArray(rows) || rows.length > 32) throw Error("Retained operation references are invalid.");
    rows.forEach(validReference);
    if (new Set(rows.map(r => r.client_nonce)).size !== rows.length || new Set(rows.filter(r => r.operation_id).map(r => r.operation_id)).size !== rows.filter(r => r.operation_id).length) throw Error("Retained operation references conflict.");
    return structuredClone(rows);
  }
  private async put(ref: OperationReference) {
    validReference(ref);
    const rows = this.references(), i = rows.findIndex(r => r.client_nonce === ref.client_nonce);
    if (rows.some((r, n) => n !== i && r.operation_id && r.operation_id === ref.operation_id) || i >= 0 && rows[i]!.operation_id && rows[i]!.operation_id !== ref.operation_id) throw Error("Operation identity changed. Nothing was resent.");
    if (i < 0) { if (rows.length >= 32) throw Error("32 operation references are retained. Recover existing work before preparing more."); rows.push(ref); }
    else rows[i] = { ...rows[i], ...ref };
    await this.storage.update(this.key, rows);
  }
  private async accept(ref: OperationReference, op: Json, historical = false) {
    if (!ownerIdentifier(op.operation_id) || op.client_nonce !== ref.client_nonce || ref.operation_id && op.operation_id !== ref.operation_id ||
      !this.client.reviewMatches(op.review) || !this.client.operationsReady ||
      !(historical && this.client.openLab) && !this.client.operationPrincipalMatches(op)) throw Error("Returned operation does not belong to this operator and Border. Nothing was resent.");
    reviewText(op);
    await this.put({ ...ref, operation_id: op.operation_id });
    this.client.assertOpen();
    return op;
  }
  private async exclusive<T>(work: () => Promise<T>): Promise<T> {
    if (this.busy) throw Error("An owner action is already in progress. Check its status before continuing.");
    this.busy = true; try { return await withOwnerState(this.storage, work); } finally { this.busy = false; }
  }
  async prepare(selection: Json): Promise<Json> {
    return this.exclusive(async () => {
      for (const ref of this.references()) {
        if (ref.not_submitted) throw Error("A rejected preparation is retained. Recover it and explicitly discard that unsubmitted reference before preparing another read.");
        const previous = await this.accept(ref, await this.client.status(ref), true);
        const unexecuted = ["refused", "revoked", "denied"].includes(previous.state) && previous.attempt_count === 0 && previous.may_have_executed === false && !previous.result;
        const received = ["completed", "refused", "failed"].includes(previous.state) && previous.result?.verified === true && previous.result?.durable_ack === true && previous.result?.ack_delivery_pending === false;
        if (previous.reconciliation_required !== false || !unexecuted && !received) throw Error("Existing cloud work is unresolved. Recover that operation before preparing another read.");
      }
      const choices = catalogChoices(await this.client.catalog());
      const selected = choices.find(c => ownerCanonical(c) === ownerCanonical(selection));
      if (!selected) throw Error("Catalog selection changed. Select the read again.");
      const ref = { client_nonce: randomUUID() };
      await this.put(ref); // Must succeed before the first prepare request.
      try { return await this.accept(ref, await this.client.prepare({ client_nonce: ref.client_nonce, ...selected })); }
      catch (error) {
        // Only the exact prepare response may prove pre-admission refusal. A
        // timeout, later 404 or missing result never supplies this evidence.
        if (error instanceof OwnerError && error.notSubmitted) await this.put({ ...ref, not_submitted: true });
        throw error;
      }
    });
  }
  async recover(reference: OperationReference): Promise<Json> {
    return this.exclusive(async () => {
      const ref = this.references().find(r => r.client_nonce === reference.client_nonce);
      if (!ref) throw Error("Select a retained operation reference.");
      if (ref.not_submitted) throw Error("This exact preparation was rejected before submission. Explicitly discard its reference to prepare another read.");
      return this.accept(ref, await this.client.status(ref), true);
    });
  }
  async decide(reviewed: Json, decision: "approve" | "deny"): Promise<Json> {
    return this.exclusive(async () => {
      const ref = this.references().find(r => r.client_nonce === reviewed.client_nonce && r.operation_id === reviewed.operation_id);
      if (!ref || ref.decision_sent) throw Error("This decision was already submitted or is unavailable. Recover the same operation; nothing was resent.");
      const current = await this.accept(ref, await this.client.status(ref), true);
      if (this.client.openLab && !this.client.operationPrincipalMatches(current)) throw Error("Historical operation reviews are recovery-only. No new decision was sent.");
      if (reviewText(current) !== reviewText(reviewed) || current.state !== "review_pending" || !current.allowed_actions?.includes(decision)) throw Error("The operation review changed or is no longer available. Recover and review it again.");
      if (decision === "approve" && !unexpiredReview(current)) throw Error("This review expired. Recover and deny it; no approval was sent.");
      if (!this.client.canDecide(current)) throw Error("Authority changed or quorum is unavailable. This review is recovery-only; no decision was sent.");
      await this.put({ ...ref, decision_sent: true });
      return this.accept({ ...ref, decision_sent: true }, await this.client.decision(current.operation_id, current.revision, current.review_digest, decision, current.review.limits.expires_at_ms));
    });
  }
  async reconcile(reference: OperationReference): Promise<Json> {
    return this.exclusive(async () => {
      const ref = this.references().find(r => r.client_nonce === reference.client_nonce);
      if (!ref?.operation_id) throw Error("Recover the operation ID first.");
      const current = await this.accept(ref, await this.client.status(ref), true);
      if (!current.allowed_actions?.includes("reconcile")) throw Error("Reconciliation is unavailable for this operation.");
      return this.accept(ref, await this.client.reconcile(ref.operation_id), true);
    });
  }
  async discardUnsubmitted(reference: OperationReference) {
    return this.exclusive(async () => {
      this.client.assertOpen();
      const rows = this.references(), ref = rows.find(r => r.client_nonce === reference.client_nonce);
      if (!ref?.not_submitted || ref.operation_id || ref.decision_sent) throw Error("Only a preparation explicitly rejected before submission can be discarded. Unknown work must be retained.");
      await this.storage.update(this.key, rows.filter(r => r.client_nonce !== ref.client_nonce));
      this.client.assertOpen();
    });
  }
}
