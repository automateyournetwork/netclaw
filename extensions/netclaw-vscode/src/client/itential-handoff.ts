import { endpoint } from "./hud";

/** Parse vscode://netclaw.netclaw/itential?hud=<host-local HUD>&code=<one-time code> (the 2.1 identity spec early slice). */
export function parseItentialHandoff(uri: { path: string; query: string }): { hud: string; code: string } {
  if (uri.path !== "/itential") throw Error("Unsupported NetClaw link.");
  const params = new URLSearchParams(uri.query);
  const code = params.get("code") || "";
  if (!/^[a-f0-9]{64}$/.test(code)) throw Error("This NetClaw sign-in link is malformed.");
  return { hud: endpoint(params.get("hud") || ""), code };
}
