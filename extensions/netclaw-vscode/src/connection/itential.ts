import * as vscode from "vscode";
import { HudClient } from "../client/hud";
import { parseItentialHandoff } from "../client/itential-handoff";
import { Profiles, ConnectionProfile } from "../state/profiles";
import { sessionKeys } from "./connect";

/**
 * The 2.1 identity spec (early slice): Itential sign-in for VS Code. A person signed in to the HUD through the
 * Itential Platform clicks "Connect VS Code"; the HUD opens
 *   vscode://netclaw.netclaw/itential?hud=<host-local HUD>&code=<one-time code>
 * and this handler trades the code for a VS Code session carrying the same Itential identity.
 * The code is single use and valid for two minutes; VS Code asks before using it.
 */
export async function itentialHandoff(
  uri: vscode.Uri,
  profiles: Profiles,
  secrets: vscode.SecretStorage,
  connect: (profile: ConnectionProfile) => Promise<unknown>,
): Promise<void> {
  if (!vscode.workspace.isTrusted) throw Error("Trust this workspace before signing in to NetClaw.");
  const { hud, code } = parseItentialHandoff(uri);
  const probe = new HudClient(hud);
  let runtime;
  try { runtime = await probe.connect(); } finally { probe.close(); }
  const choice = await vscode.window.showInformationMessage(
    "Sign in to this NetClaw HUD with your Itential identity?",
    { modal: true, detail: `${hud}\n${runtime.kind} · ${runtime.installationId}\n\nOnly continue if you just clicked Connect VS Code in this HUD.` },
    "Sign in",
  );
  if (choice !== "Sign in") return;
  const existing = profiles.list().find(p => (p.mode ?? "local") === "local" && p.url === hud && p.installationId === runtime.installationId);
  const profile = existing || await profiles.save({ label: `NetClaw HUD (${new URL(hud).port})`, url: hud, installationId: runtime.installationId, harness: runtime.kind });
  const key = sessionKeys(profile).local;
  const client = new HudClient(hud, runtime.installationId, async cookie => {
    if (cookie) await secrets.store(key, cookie); else await secrets.delete(key);
  });
  let who: { username?: string } = {};
  try {
    await client.connect();
    who = await client.request("POST", "/api/hud/itential/exchange", undefined, 15000, { "x-netclaw-handoff": code }) as { username?: string };
  } finally { client.close(); }
  await connect(profile);
  void vscode.window.showInformationMessage(`Signed in to NetClaw as ${who.username || "your Itential user"} (Itential).`);
}
