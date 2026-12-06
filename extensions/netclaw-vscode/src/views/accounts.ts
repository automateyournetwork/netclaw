import * as vscode from "vscode";
import type { AccountChange, AccountSummary, OwnerClient } from "../client/owner";

const labels = {
  link: "Link external identity", unlink: "Unlink external identity",
  add: "Add account", update: "Edit account", enable: "Enable account", disable: "Disable account",
  revoke: "Revoke sessions", "reset-password": "Reset password", "change-password": "Change my password",
} as const;
type Action = keyof typeof labels;

async function password(title: string, current = false) {
  return vscode.window.showInputBox({
    title, password: true, ignoreFocusOut: true,
    validateInput: value => {
      const length = Array.from(value).length;
      return length < (current ? 1 : 15) || length > 256 ? current ? "Enter your current password." : "Use 15–256 characters." : undefined;
    },
  });
}

async function edit(action: Action, subject: string, row?: AccountSummary): Promise<AccountChange | undefined> {
  if (action === "change-password") {
    const previous = await password("Your current Border password", true);
    if (!previous) return;
    const value = await password("Your new Border password");
    if (value) return {action, current_password:previous, password:value};
    return;
  }
  const name = row?.name || await vscode.window.showInputBox({title:"New Border username",ignoreFocusOut:true,
    validateInput: value => /^[a-z][a-z0-9._-]{0,63}$/.test(value) ? undefined : "Start with a lowercase letter. Use up to 64 lowercase letters, digits, dots, hyphens or underscores."});
  if (!name) return;
  if (action === "link" || action === "unlink") {
    const issuer = await vscode.window.showInputBox({title:"External issuer", ignoreFocusOut:true});
    if (!issuer) return;
    const external = await vscode.window.showInputBox({title:"Immutable external subject", ignoreFocusOut:true});
    if (external) return {action,name,issuer,subject:external};
    return;
  }
  if (action === "add" || action === "update") {
    const display = await vscode.window.showInputBox({title:"Display name for " + name,value:row?.display_name || "",ignoreFocusOut:true,
      validateInput: value => value.trim() && Array.from(value).length <= 200 ? undefined : "Enter a display name of up to 200 characters."});
    if (!display) return;
    const roles = row?.admin ? ["Administrator","Operator"] : ["Operator","Administrator"];
    const role = row?.admin && row.subject !== subject ? "Administrator" : await vscode.window.showQuickPick(roles,{title:"Role for " + name});
    if (!role) return;
    const admin = role === "Administrator";
    if (action === "update") {
      if (row?.subject === subject && row.admin && !admin) {
        const previous = await password("Confirm your current password to give up administrator access",true);
        if (!previous) return;
        return {action,name,display,admin,current_password:previous};
      }
      return {action,name,display,admin};
    }
    const initial = await password("Initial password for " + name);
    if (initial) return {action,name,display,admin,password:initial};
    return;
  }
  if (action === "reset-password") {
    const value = await password("New password for " + name);
    if (value) return {action,name,password:value};
    return;
  }
  return {action,name};
}

export async function manageBorderAccounts(client: OwnerClient, current: () => void) {
  const session = client.sessionState;
  if (!client.accountAccess || !session) throw Error("Sign in to a named Border account.");
  const subject = session.principal.subject;
  let action: Action = "change-password", row: AccountSummary | undefined;
  if (session.principal.roles[0] === "owner") {
    const accounts = await client.listAccounts(subject); current();
    const items: {label:string;description?:string;row?:AccountSummary;action?:Action}[] = [
      {label:labels.add,action:"add"}, {label:labels["change-password"],action:"change-password"},
      ...accounts.map(account => ({label:account.name,row:account,description:[account.display_name,account.admin?"Administrator":"Operator",account.disabled?"Disabled":"Enabled"].join(" · ")})),
    ];
    const selected = await vscode.window.showQuickPick(items,{title:"Manage Border accounts",placeHolder:client.base});
    if (!selected) return;
    row = selected.row;
    if (row) {
      const actions: Action[] = ["update",row.disabled?"enable":"disable","revoke"];
      if (client.ssoAvailable) actions.push("link","unlink");
      if (!row.admin && row.subject !== subject) actions.push("reset-password");
      const choice = await vscode.window.showQuickPick(actions.map(value=>({label:labels[value],action:value})),{title:"Manage " + row.name});
      if (!choice) return;
      action = choice.action;
    } else if (selected.action) action = selected.action;
  }
  current();
  const change = await edit(action,subject,row);
  if (!change) return;
  const target = "name" in change ? change.name : session.principal.display_name;
  const details = [client.base, target];
  if ("issuer" in change) details.push("External issuer: " + change.issuer,"External subject: " + change.subject);
  if ("admin" in change) details.push(change.display,change.admin ? "Administrator" : "Operator");
  if (action === "reset-password") details.push("Only accounts that have never held administrator access are eligible.");
  if (["update","revoke","disable","reset-password","change-password"].includes(action)) details.push("Existing sessions for this account will be revoked.");
  const confirmed = await vscode.window.showWarningMessage(labels[action] + "?", {modal:true,detail:details.join("\n")},labels[action]);
  if (confirmed !== labels[action]) return;
  current();
  await client.changeAccount(subject,change,row?.subject);
  current();
  void vscode.window.showInformationMessage("Border account updated.");
}
