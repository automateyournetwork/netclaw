import * as vscode from "vscode";
import path from "node:path";
import { openTeamKnowledge } from "./team-knowledge";
import { openPersonalMemory } from "./personal-memory";
import { randomUUID } from "node:crypto";
import {
  OwnerClient,
  OwnerError,
  installationIdentifier,
} from "../client/owner";
import { LocalState } from "../state/local";
import type { Json } from "../client/hud";
import { scopeOf, scopeBadgeHtml, scopedTitle, scopeDescription } from "./scope-labels";

const kinds = ["conversation", "message", "file", "canvas", "job", "terminal"];
const escaped = (value: string) =>
  value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export async function openNamedWorkspace(
  client: OwnerClient,
  local: LocalState,
  current: () => void,
  changed: vscode.Event<void>,
) {
  const scope = client.workspaceSession(),
    key = "workspace.pending." + client.referenceKey + "." + scope.subject;
  const token = new vscode.CancellationTokenSource();
  let panel: vscode.WebviewPanel | undefined,
    probing = false,
    usingTeamKnowledge = false;
  const check = () => {
    if (token.token.isCancellationRequested) throw Error("The workspace session has changed.");
    current();
    scope.current();
  };
  const clear = () => {
    token.cancel();
    panel?.dispose();
  };
  const subscription = changed(() => {
    try {
      check();
    } catch {
      clear();
    }
  });
  const timer = setInterval(async () => {
    if (probing) return;
    probing = true;
    try {
      const directory = await client.workspace(scope);
      if (usingTeamKnowledge && directory.teamKnowledge?.schema !== 1) clear();
    } catch {
      clear();
    } finally {
      probing = false;
    }
  }, 15000);
  async function inspect(id: unknown) {
    if (!installationIdentifier(id))
      throw Error("Invalid workspace identifier.");
    let { item } = await client.workspace(scope, { action: "read", id });
    check();
    if (
      item?.id !== id ||
      typeof item.content !== "string" ||
      typeof item.title !== "string"
    )
      throw Error("The Border returned an invalid item.");
    if (item.kind === "file" || item.kind === "canvas") {
      const actions =
        item.kind === "file" ? ["View file", "Save file"] : ["View Canvas"];
      if (!item.encoding && installationIdentifier(item.revision))
        actions.push("Edit " + item.kind);
      const choice = await vscode.window.showQuickPick(
        actions,
        { title: item.title },
        token.token,
      );
      check();
      if (!choice) return;
      if (choice.startsWith("Edit ")) {
        const edit = await vscode.window.showQuickPick(
          ["Append a line", "Replace contents"],
          { title: item.title },
          token.token,
        );
        check();
        if (!edit) return;
        const prefix =
          edit === "Append a line" && item.content ? item.content + "\n" : "";
        const line = await vscode.window.showInputBox(
          {
            title:
              edit === "Append a line" ? "Line to append" : "Replacement text",
            validateInput: (value) =>
              Buffer.byteLength(prefix + value) > 32768
                ? "Content exceeds 32 KiB."
                : undefined,
          },
          token.token,
        );
        check();
        if (line === undefined) return;
        const confirmed = await submit({
          action: "revise",
          id,
          revision: item.revision,
          content: prefix + line,
        });
        if (confirmed !== id)
          throw Error("The Border returned a different workspace item.");
        item = (await client.workspace(scope, { action: "read", id })).item;
        check();
        if (
          item?.id !== id ||
          typeof item.content !== "string" ||
          typeof item.title !== "string"
        )
          throw Error("Invalid revised item.");
      }
      if (choice === "Save file") {
        const destination = await vscode.window.showSaveDialog({
          title: "Save workspace file",
          saveLabel: "Save file",
        });
        check();
        if (!destination) return;
        if (destination.scheme !== "file")
          throw Error("Choose a local destination.");
        const fresh = (await client.workspace(scope, { action: "read", id }))
          .item;
        check();
        if (
          fresh?.id !== id ||
          fresh.kind !== "file" ||
          typeof fresh.content !== "string"
        )
          throw Error("Invalid workspace file.");
        const bytes = Buffer.from(
          fresh.content,
          fresh.encoding === "base64" ? "base64" : "utf8",
        );
        if (bytes.length > (fresh.encoding === "base64" ? 24576 : 32768))
          throw Error("The workspace file exceeds its limit.");
        await vscode.workspace.fs.writeFile(destination, bytes);
        return;
      }
    }
    panel = vscode.window.createWebviewPanel(
      "netclaw.privateWorkspace",
      scopedTitle("Private workspace", scopeOf("workspace")),
      vscode.ViewColumn.Active,
      { enableScripts: false, localResourceRoots: [] },
    );
    panel.webview.html =
      '<!doctype html><html><head><meta charset="UTF-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'"></head><body>' +
      scopeBadgeHtml(scopeOf("workspace")) +
      "<h1>" +
      escaped(item.title) +
      "</h1><pre>" +
      escaped(
        item.encoding === "base64"
          ? Buffer.from(item.content, "base64").toString("hex")
          : item.content,
      ) +
      "</pre></body></html>";
    await new Promise<void>((resolve) => panel!.onDidDispose(resolve));
    panel = undefined;
  }
  const references = () => {
    const ids = local.get<string[]>(key, []);
    if (
      !Array.isArray(ids) ||
      ids.length > 16 ||
      ids.some((id) => !installationIdentifier(id))
    )
      throw Error("Invalid workspace recovery references.");
    return ids;
  };
  async function forget(nonce: string) {
    await local.update(
      key,
      references().filter((id) => id !== nonce),
    );
    client.workspaceDrafts.delete(nonce);
  }
  async function submit(command: Json, nonce: string = randomUUID()) {
    const ids = references();
    if (!ids.includes(nonce)) {
      if (ids.length >= 16)
        throw Error("Check a previous workspace request first.");
      await local.update(key, [...ids, nonce]);
    }
    check();
    client.workspaceDrafts.set(nonce, { command, current: scope.current });
    let result;
    try {
      result = await client.workspace(scope, { ...command, nonce });
    } catch (e) {
      if (e instanceof OwnerError && e.notSubmitted) await forget(nonce);
      throw e;
    }
    if (!installationIdentifier(result.id))
      throw Error("The workspace request is unconfirmed.");
    await forget(nonce);
    return result.id;
  }
  try {
    const { items, personalMemory, teamKnowledge } = await client.workspace(scope);
    if (
      !Array.isArray(items) ||
      items.some(
        (row) =>
          !row ||
          !installationIdentifier(row.id) ||
          typeof row.title !== "string" ||
          typeof row.kind !== "string" ||
          typeof row.state !== "string",
      )
    )
      throw Error("The Border returned an invalid workspace directory.");
    const saved = references();
    const pick = await vscode.window.showQuickPick(
      [
        ...(teamKnowledge?.schema === 1 ? [{
          label: "Team knowledge", id: "knowledge",
          description: scopeDescription(scopeOf("knowledge"), Number.isSafeInteger(teamKnowledge.suggestionCount) && teamKnowledge.suggestionCount > 0
            ? teamKnowledge.suggestionCount + " private suggestion" + (teamKnowledge.suggestionCount === 1 ? "" : "s") : undefined),
        }] : []),
        ...(personalMemory?.schema === 1 ? [{ label: "Personal memory", id: "memory", description: scopeDescription(scopeOf("memory")) }] : []),
        ...(saved.length < 16
          ? [{ label: "Create workspace item", id: "create" }]
          : []),
        ...saved.map((nonce) => ({
          label: "Check previous request",
          description: nonce,
          id: "lookup/" + nonce,
        })),
        ...items.map((row: Json) => ({
          label: row.title as string,
          description: scopeDescription(scopeOf("workspace"), row.kind + " · " + row.state),
          id: row.id as string,
        })),
      ],
      { title: "Private workspace (Personal; team knowledge is Shared)", ignoreFocusOut: false },
      token.token,
    );
    check();
    if (!pick) return;
    if (pick.id === "knowledge") {
      usingTeamKnowledge = true;
      return await openTeamKnowledge(client, scope, token.token, check);
    }
    if (pick.id === "memory") return await openPersonalMemory(client, scope, token.token, check);
    if (pick.id.startsWith("lookup/")) {
      const nonce = pick.id.slice(7),
        draft = client.workspaceDrafts.get(nonce);
      let id;
      const choice = draft
        ? await vscode.window.showQuickPick(
            ["Check committed result", "Retry original request"],
            { title: "Recover previous workspace request" },
            token.token,
          )
        : "Check committed result";
      check();
      if (!choice) return;
      if (draft && choice === "Retry original request") {
        check();
        draft.current();
        id = await submit(draft.command, nonce);
      } else {
        check();
        const result = await client.workspace(scope, {
          action: "lookup",
          nonce,
        });
        if (!installationIdentifier(result.id))
          throw Error("The previous request is still unconfirmed.");
        id = result.id;
        await forget(nonce);
      }
      await inspect(id);
      return;
    }
    if (pick.id !== "create") {
      const row = items.find((r: Json) => r.id === pick.id);
      if (row.kind === "terminal" && saved.length < 16) {
        const action = await vscode.window.showQuickPick(
          ["Open terminal record", "Send read-only command"],
          { title: row.title },
          token.token,
        );
        check();
        if (!action) return;
        if (action === "Send read-only command") {
          const content = await vscode.window.showInputBox(
            {
              title: "Read-only terminal command",
              validateInput: (v) =>
                v.trim() && Buffer.byteLength(v) <= 2048
                  ? undefined
                  : "Enter a read-only command within 2 KiB.",
            },
            token.token,
          );
          check();
          if (!content) return;
          const id = await submit({ action: "input", id: row.id, content });
          await inspect(id);
          return;
        }
      }
      if (
        row.kind === "job" &&
        ["admitted", "running"].includes(row.state) &&
        saved.length < 16
      ) {
        const action = await vscode.window.showQuickPick(
          ["Open job", "Request cancellation"],
          { title: row.title },
          token.token,
        );
        check();
        if (!action) return;
        if (action === "Request cancellation")
          await submit({ action: "cancel", id: row.id });
      }
      await inspect(pick.id);
      return;
    }
    const kind = await vscode.window.showQuickPick(
      kinds,
      { title: "Item type" },
      token.token,
    );
    check();
    if (!kind) return;
    let parent = null;
    if (kind !== "conversation") {
      const selected = await vscode.window.showQuickPick(
        items
          .filter((r: Json) => r.kind === "conversation")
          .map((r: Json) => ({ label: r.title as string, id: r.id as string })),
        { title: "Select the conversation" },
        token.token,
      );
      check();
      if (!selected) return;
      parent = selected.id;
    }
    let title: string | undefined,
      content: string,
      encoding: "base64" | undefined;
    if (kind === "file") {
      const files = await vscode.window.showOpenDialog({
        title: "Choose a workspace file",
        canSelectMany: false,
        canSelectFiles: true,
        canSelectFolders: false,
      });
      check();
      if (!files?.length) return;
      const file = files[0]!;
      if (file.scheme !== "file") throw Error("Choose a local file.");
      const info = await vscode.workspace.fs.stat(file);
      if (!(info.type & vscode.FileType.File) || info.size > 32768)
        throw Error("Choose a regular file up to 32 KiB.");
      const bytes = await vscode.workspace.fs.readFile(file);
      check();
      if (bytes.byteLength > 32768)
        throw Error("The selected file exceeds 32 KiB.");
      title = path.basename(file.fsPath);
      try {
        content = new TextDecoder("utf-8", {
          fatal: true,
          ignoreBOM: true,
        }).decode(bytes);
        if (/[\x00-\x08\x0b\x0e-\x1f]/.test(content)) throw Error();
      } catch {
        if (bytes.length > 24576)
          throw Error("Binary files may contain up to 24 KiB.");
        content = Buffer.from(bytes).toString("base64");
        encoding = "base64";
      }
    } else {
      title = await vscode.window.showInputBox(
        {
          title: "Workspace title",
          validateInput: (value) =>
            value.trim() && [...value].length <= 160
              ? undefined
              : "Enter 1–160 characters.",
        },
        token.token,
      );
      check();
      if (!title) return;
      const limit = ["job", "message", "terminal"].includes(kind)
        ? 16384
        : 32768;
      const entered = await vscode.window.showInputBox(
        {
          title: kind === "job" ? "Job request" : "Item content",
          validateInput: (value) =>
            Buffer.byteLength(value) <= limit
              ? undefined
              : "Content exceeds " + limit / 1024 + " KiB.",
        },
        token.token,
      );
      check();
      if (entered === undefined) return;
      content = entered;
    }
    const id = await submit({
      action: "create",
      kind,
      parent,
      title: title.trim(),
      content,
      ...(encoding ? { encoding } : {}),
    });
    await inspect(id);
  } finally {
    clearInterval(timer);
    subscription.dispose();
    token.dispose();
    panel?.dispose();
  }
}
