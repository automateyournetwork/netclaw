/**
 * NetClaw 2.0 client/Border version gate (owner decision 2026-12-09).
 *
 * A 2.0 Border advertises `netclaw: { version, minimumClient }` in /api/runtime.
 * A client older than `minimumClient` stops with a clear message and an update
 * action. A Border that reports no version, or an older major, still connects;
 * the client only warns so the administrator can upgrade it.
 */
type Json = Record<string, any>;
export type Version = [number, number, number];

// Unknown until activate() records the packaged version; an unknown version never blocks.
let clientVersion = "";
export function setClientVersion(version: string) { if (parseVersion(version)) clientVersion = version; }
export function currentClientVersion() { return clientVersion; }

export function parseVersion(value: unknown): Version | undefined {
  if (typeof value !== "string") return undefined;
  const m = /^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$/.exec(value);
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : undefined;
}
export function compareVersions(a: Version, b: Version) {
  for (let i = 0; i < 3; i++) if (a[i]! !== b[i]!) return a[i]! < b[i]! ? -1 : 1;
  return 0;
}

export class ClientOutdatedError extends Error {
  readonly code = "client_outdated";
  constructor(readonly borderVersion: string, readonly minimumClient: string, readonly client: string) {
    super(`This Border runs NetClaw ${borderVersion} and needs the NetClaw extension ${minimumClient} or later. You have ${client}. Update the extension, then reconnect.`);
  }
}

export type BorderVersion = { border?: string; minimumClient?: string; notice?: string };

/** Throws ClientOutdatedError when this client is too old for the Border. */
export function borderVersionGate(runtime: Json, client = clientVersion): BorderVersion {
  const info = runtime && typeof runtime.netclaw === "object" && runtime.netclaw ? runtime.netclaw : undefined;
  const border = parseVersion(info?.version), minimum = parseVersion(info?.minimumClient), mine = parseVersion(client);
  if (border && minimum && mine && compareVersions(mine, minimum) < 0)
    throw new ClientOutdatedError(info.version, info.minimumClient, client);
  if (mine && (!border || border[0] < mine[0]))
    return { border: border ? info.version : undefined, minimumClient: minimum ? info.minimumClient : undefined,
      notice: `This Border ${border ? "runs NetClaw " + info.version : "does not report a NetClaw version (1.x)"}. Multi-user sign-in and other ${mine[0]}.0 features need a ${mine[0]}.0 Border. Ask your administrator to upgrade it.` };
  return { border: border ? info.version : undefined, minimumClient: minimum ? info.minimumClient : undefined };
}
