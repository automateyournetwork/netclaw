import * as vscode from "vscode";
import {randomUUID} from "node:crypto";
import {OwnerClient} from "../client/owner";
import type {Json} from "../client/hud";
import {LocalState} from "../state/local";

const {availableActions, reviewerInbox, reviewDetails, submitDecision, executeApproved, executionStatus, peerEligibility, knowledgeMatches} =
  require("../../../../ui/netclaw-visual/src/shared/access-review.js") as {
    availableActions(value:Json): string[];
    reviewerInbox(value:Json): {review_id:string;revision:number}[];
    reviewDetails(row:Json,id:string): Json;
    peerEligibility(result:Json,peer:string,member:string): Json;
    knowledgeMatches(result:Json,collection:string,limit:number): Json[];
    executionStatus(result:Json,id:string): Json;
    executeApproved(options:{call:(body:Json)=>Promise<Json>;subject:string;reviewed:Json;markSent:(id:string)=>Promise<void>}):Promise<Json>;
    submitDecision(options:{call:(body:Json)=>Promise<Json>;subject:string;reviewed:Json;decision:string;markSent:(id:string,revision:number)=>Promise<void>}):Promise<Json>
  };

export async function openResourceAccess(client:OwnerClient, storage:LocalState, current:()=>void,
  display:(value:unknown,title:string)=>Promise<void>) {
  const session = client.resourceSession(), subject = session.subject;
  const call = async (body:Json) => { current(); const value = await session.call(body); current(); return value; };
  const capabilities = availableActions(await call({action:"capabilities"}));
  const prefix = client.referenceKey+".resource."+subject;
  const lastReview = storage.get<string>(prefix+".review","");
  const diagnostic = storage.get<string>(prefix+".diagnostic","");
  const prep = storage.get<{plan_id:string;client_nonce:string}|null>(prefix+".preparation",null);
  const labels = [
    ["prepare","Prepare managed change"],["prepare_status","Recover original preparation"],
    ["execute","Execute approved change"],["execute_status","Check original execution"],
    ["inbox","Assigned reviews"],["status","Check original review status"],["audit","Audit last hour"],["knowledge_search","Search authorized knowledge"],
    ["device_diagnose","Read a mapped device"],["device_status","Check original device diagnostic"],
    ["peer_check","Check peer permission"],["diagnose","Diagnose subnet"],["diagnose_status","Check original diagnostic"]
  ];
  const picked = await vscode.window.showQuickPick(labels.filter(([a]) => a && capabilities.includes(a)).map(([action,label])=>({action,label:label!})),{title:"Resource access"});
  if (!picked) return;
  if (picked.action === "inbox") {
    const rows = reviewerInbox(await call({action:"inbox"}));
    if (!rows.length) {await vscode.window.showInformationMessage("No pending reviews.");return;}
    const entry = await vscode.window.showQuickPick(rows.map(row=>({label:row.review_id,description:"Revision "+row.revision})),{title:"Assigned reviews"});
    if (!entry || !capabilities.includes("review")) return;
    const reviewed = reviewDetails(await call({action:"review",review_id:entry.label}),entry.label);
    await storage.update(prefix+".review",entry.label);
    await display(reviewed,"Exact resource review");
    if (reviewed.requester === subject || !capabilities.includes("decide") || reviewed.state !== "pending" || reviewed.expires_ms <= Date.now()) return;
    const answer = await vscode.window.showInformationMessage("Decide this exact resource review?",{
      modal:true,detail:JSON.stringify(reviewed,null,2)
    },"Approve","Reject");
    if (!answer) return;
    const result = await submitDecision({call, subject, reviewed, decision:answer === "Approve" ? "approve" : "reject", markSent: async (id,revision) => {
      session.current(); current();
      const key = prefix+".decision."+id+"."+revision;
      if (storage.get(key,false)) throw Error("Decision already sent. Check the original review status.");
      await storage.update(key,true);
    }});
    await display(result,"Resource decision");return;
  }
  if (picked.action === "prepare_status" || picked.action === "prepare") {
    if (prep) {
      const result = await call({action:"prepare_status",...prep});
      await display(reviewDetails(result,result.review_id),"Original change preparation");
      await storage.update(prefix+".review",result.review_id);
      if (picked.action === "prepare_status" || !await vscode.window.showInformationMessage("Start another preparation?",{modal:true,detail:"The original review remains available under "+result.review_id},"Choose plan")) return;
    } else if (picked.action === "prepare_status") return;
    const plan = await vscode.window.showInputBox({title:"Managed plan ID"});
    if (!plan) return;
    const ref = {plan_id:plan,client_nonce:randomUUID()};
    current();session.current();await storage.update(prefix+".preparation",ref);
    const result = await call({action:"prepare",...ref});
    await storage.update(prefix+".review",result.review_id);
    await display(reviewDetails(result,result.review_id),"Prepared change review");return;
  }
  if (picked.action === "execute" || picked.action === "execute_status") {
    const last = storage.get<string>(prefix+".execution",lastReview);
    const id = await vscode.window.showInputBox({title:"Original execution review ID",value:last});
    if (!id) return;
    if (picked.action === "execute_status") {
      await display(executionStatus(await call({action:"execute_status",review_id:id}),id),"Original execution");return;
    }
    const reviewed=reviewDetails(await call({action:"status",review_id:id}),id);
    if (reviewed.requester !== subject || reviewed.action !== "execute" || reviewed.state !== "approved" || reviewed.expires_ms <= Date.now())
      throw Error("A current approved change belonging to this requester is required.");
    const marker=prefix+".executed."+id;
    if (storage.get(marker,false)) throw Error("Execution was submitted. Check the original execution.");
    const answer=await vscode.window.showWarningMessage("Execute approved revision "+reviewed.revision+"?",{modal:true,detail:JSON.stringify(reviewed,null,2)},"Execute");
    if (!answer) return;
    const result=await executeApproved({call,reviewed,subject,markSent:async()=> {
      current();session.current();
      if (storage.get(marker,false)) throw Error("Execution was submitted. Check the original execution.");
      await storage.update(prefix+".execution",id);await storage.update(marker,true);
    }});
    await display(result,"Original execution");return;
  }
  if (picked.action === "knowledge_search") {
    const collection = await vscode.window.showInputBox({title:"Knowledge collection ID"});
    if (!collection) return;
    const query = await vscode.window.showInputBox({title:"Search terms",validateInput:value=>value.trim() && value.length<=160 ? null : "Enter up to 160 characters."});
    if (!query) return;
    const result=await call({action:"knowledge_search",collection,query,limit:10});
    await display(knowledgeMatches(result,collection,10),"Authorized knowledge");return;
  }
  if (picked.action === "audit") {
    const to_ms = Date.now();
    await display((await call({action:"audit",from_ms:to_ms-3600000,to_ms,limit:25})).events,"Authorized audit events");return;
  }
  if (picked.action === "status") {
    const id = await vscode.window.showInputBox({title:"Original review ID",value:lastReview});
    if (id) await display(await call({action:"status",review_id:id}),"Original review status");return;
  }
  if (picked.action === "device_diagnose" || picked.action === "device_status") {
    const key = prefix+".device", last=storage.get<string>(key,"");
    if (picked.action === "device_status") {
      if (last) await display(await call({action:"device_status",client_nonce:last}),"Original device diagnostic");
      return;
    }
    if (last) {
      const previous=await call({action:"device_status",client_nonce:last});
      if (!["succeeded","refused"].includes(previous.state)) throw Error("Recover the original device diagnostic before starting another.");
    }
    const member = await vscode.window.showInputBox({title:"Executing member ID"});
    if (!member) return;
    const device=await vscode.window.showInputBox({title:"Qualified device ID"});
    if (!device) return;
    const tool=await vscode.window.showQuickPick([{label:"NetBox device summary",id:"netbox-device-summary"},{label:"Show version",id:"pyats_run_show_command"}],{title:"Device diagnostic"});
    if (!tool) return;
    session.current();current();
    const client_nonce=randomUUID();await storage.update(key,client_nonce);
    await display(await call({action:"device_diagnose",member_id:member,device,tool:tool.id,client_nonce}),"Device diagnostic");
    return;
  }
  if (picked.action === "diagnose_status") {
    const id = await vscode.window.showInputBox({title:"Original diagnostic reference",value:diagnostic});
    if (id) await display(await call({action:"diagnose_status",client_nonce:id}),"Original diagnostic");return;
  }
  if (picked.action === "diagnose" || picked.action === "peer_check") {
    const member = await vscode.window.showInputBox({title:"Executing member ID"});
    if (!member) return;
    const cidr = await vscode.window.showInputBox({title:"Subnet (CIDR)"});
    if (!cidr) return;
    if (picked.action === "peer_check") {
      const peer = await vscode.window.showInputBox({title:"Peer cluster ID"});
      if (!peer) return;
      const value = await call({action:"peer_check",peer_cluster_id:peer,member_id:member,tool:"subnet_calculator",arguments:{cidr}});
      await display(peerEligibility(value,peer,member),"Peer permission check");return;
    }
    if (diagnostic) {
      const result = await call({action:"diagnose_status",client_nonce:diagnostic});
      if (!["succeeded","refused"].includes(result.state)) throw Error("Recover the prior diagnostic before starting another.");
    }
    session.current();current();
    const nonce = randomUUID();await storage.update(prefix+".diagnostic",nonce);
    await display(await call({action:"diagnose",client_nonce:nonce,member_id:member,tool:"subnet_calculator",arguments:{cidr}}),"Subnet diagnostic");
  }
}
