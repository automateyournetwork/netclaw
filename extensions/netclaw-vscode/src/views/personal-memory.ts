import * as vscode from "vscode";
import { installationIdentifier, OwnerClient } from "../client/owner";
import type { Json } from "../client/hud";

type Memory = {
  id: string;
  revision: string;
  conversation: string;
  created: number;
  expires: number;
  content: string;
};

function records(reply: Json): Memory[] {
  if (
    !Array.isArray(reply.memories) ||
    reply.memories.some(
      (row: Memory) =>
        !row ||
        ![row.id, row.revision, row.conversation].every(
          installationIdentifier,
        ) ||
        typeof row.content !== "string" ||
        !row.content.trim() ||
        Buffer.byteLength(row.content) > 2048 ||
        !Number.isSafeInteger(row.created) ||
        !Number.isSafeInteger(row.expires) ||
        row.expires <= row.created,
    )
  ) {
    throw Error("The Border returned invalid personal memories.");
  }
  return reply.memories
    .filter((row: Memory) => row.expires > Date.now())
    .map(
      ({ id, revision, conversation, created, expires, content }: Memory) => ({
        id,
        revision,
        conversation,
        created,
        expires,
        content,
      }),
    );
}

const escape = (value: string) =>
  value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export async function openPersonalMemory(
  client: OwnerClient,
  scope: ReturnType<OwnerClient["workspaceSession"]>,
  token: vscode.CancellationToken,
  checkWorkspace: () => void,
) {
  const session = new vscode.CancellationTokenSource();
  const cancelled = token.onCancellationRequested(() => session.cancel());
  const check = () => {
    checkWorkspace();
    if (
      session.token.isCancellationRequested ||
      !client.sessionState ||
      client.sessionState.expires_ms <= Date.now()
    )
      throw Error(
        "Reopen personal memory to refresh your account and memories.",
      );
  };
  const call = async (command: Json) => {
    check();
    const reply = await client.workspace(scope, command);
    check();
    return reply;
  };
  let expiry: NodeJS.Timeout | undefined;
  function expireAt(time: number) {
    clearTimeout(expiry);
    const end = Math.min(time, client.sessionState?.expires_ms ?? Date.now());
    // Long retention windows can exceed the Node timer range.
    const arm = () => {
      const remaining = end - Date.now();
      if (remaining <= 0) session.cancel();
      else expiry = setTimeout(arm, Math.min(remaining, 2147483647));
    };
    arm();
  }
  try {
    let query = "";
    for (;;) {
      expireAt(Infinity);
      const rows = records(
        await call(
          query
            ? { action: "memory_search", query }
            : { action: "memory_list" },
        ),
      );
      expireAt(Math.min(...rows.map((row) => row.expires)));
      const picked = await vscode.window.showQuickPick(
        [
          { label: "Search personal memories", id: "search" },
          ...(query ? [{ label: "Show all memories", id: "all" }] : []),
          { label: "Export personal memories", id: "export" },
          ...rows.map((row) => ({
            label: row.content.replace(/\s+/g, " ").slice(0, 120),
            description: new Date(row.created).toLocaleString(),
            id: row.id,
          })),
        ],
        {
          title: query ? "Personal memory search results" : "Personal memory",
          placeHolder: rows.length
            ? "Choose a memory or action"
            : "No saved memories match",
        },
        session.token,
      );
      if (!picked) return;
      check();
      if (picked.id === "all") {
        query = "";
        continue;
      }
      if (picked.id === "search") {
        const entered = await vscode.window.showInputBox(
          {
            title: "Search personal memories",
            validateInput: (value) =>
              !value.trim() || Buffer.byteLength(value) > 1024
                ? "Enter a query within 1 KiB."
                : undefined,
          },
          session.token,
        );
        if (!entered) return;
        query = entered.trim();
        continue;
      }
      if (picked.id === "export") {
        const uri = await vscode.window.showSaveDialog({
          title: "Export personal memories",
          filters: { JSON: ["json"] },
          saveLabel: "Save personal memories",
        });
        if (!uri) return;
        if (uri.scheme !== "file") throw Error("Choose a local JSON file.");
        const exported = await call({ action: "memory_export" });
        if (exported.schemaVersion !== 1)
          throw Error("Invalid personal memory export.");
        const memories = records(exported);
        await vscode.workspace.fs.writeFile(
          uri,
          Buffer.from(
            JSON.stringify({ schemaVersion: 1, memories }, null, 2) + "\n",
          ),
        );
        return;
      }
      const row = rows.find((record) => record.id === picked.id);
      if (!row || row.expires <= Date.now())
        throw Error("This memory has expired.");
      expireAt(row.expires);
      const action = await vscode.window.showQuickPick(
        ["Read full memory", "Correct memory", "Erase memory"],
        { title: "Personal memory actions" },
        session.token,
      );
      if (!action) return;
      check();
      if (action === "Read full memory") {
        const panel = vscode.window.createWebviewPanel(
          "netclaw.personalMemory",
          "Personal memory",
          vscode.ViewColumn.Active,
          { enableScripts: false, localResourceRoots: [] },
        );
        const listener = session.token.onCancellationRequested(() =>
          panel.dispose(),
        );
        try {
          panel.webview.html =
            '<!doctype html><html><head><meta charset="UTF-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'"></head><body><h1>Personal memory</h1><pre>' +
            escape(row.content) +
            "</pre><p>Captured " +
            escape(new Date(row.created).toLocaleString()) +
            " · Expires " +
            escape(new Date(row.expires).toLocaleString()) +
            "</p><p>Source conversation " +
            escape(row.conversation) +
            "</p></body></html>";
          await new Promise<void>((resolve) => panel.onDidDispose(resolve));
        } finally {
          listener.dispose();
          panel.dispose();
        }
        return;
      }
      let reply: Json;
      if (action === "Correct memory") {
        const content = await vscode.window.showInputBox(
          {
            title: "Correct personal memory",
            value: row.content,
            validateInput: (value) =>
              !value.trim() || Buffer.byteLength(value) > 2048
                ? "Enter a correction within 2 KiB."
                : undefined,
          },
          session.token,
        );
        if (!content || content === row.content) return;
        reply = await call({
          action: "memory_correct",
          id: row.id,
          revision: row.revision,
          content,
        });
      } else {
        const confirmed = await vscode.window.showQuickPick(
          ["Keep memory", "Confirm erasure"],
          { title: "Erase this personal memory?" },
          session.token,
        );
        if (confirmed !== "Confirm erasure") return;
        reply = await call({
          action: "memory_erase",
          id: row.id,
          revision: row.revision,
        });
      }
      if (reply.id !== row.id)
        throw Error("Refresh personal memory to check the change.");
    }
  } finally {
    clearTimeout(expiry);
    cancelled.dispose();
    session.dispose();
  }
}
