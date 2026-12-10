import TeamKnowledge from './TeamKnowledge.jsx';
import PersonalMemory from "./PersonalMemory.jsx";
import WorkspaceCanvas from "./WorkspaceCanvas.jsx";
import React, { useEffect, useRef, useState } from "react";
import { ScopeBadge } from "./IdentityBar.jsx";

const kinds = ["conversation", "message", "file", "canvas", "job", "terminal"];
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
function fileValue(buffer) {
  const data = new Uint8Array(buffer);
  if (data.length > 32768) throw Error("Text files may contain up to 32 KiB.");
  try {
    const content = new TextDecoder("utf-8", {
      fatal: true,
      ignoreBOM: true,
    }).decode(data);
    if (!/[\x00-\x08\x0b\x0e-\x1f]/.test(content)) return { content };
  } catch {
    /* Binary input has a smaller encoded bound. */
  }
  if (data.length > 24576)
    throw Error("Binary files may contain up to 24 KiB.");
  return { encoding: "base64", content: btoa(String.fromCharCode(...data)) };
}
const bytes = (text) => new TextEncoder().encode(text).byteLength;

function WorkspaceEditor({ item, busy, save }) {
  const [draft, setDraft] = useState(null);
  if (draft === null)
    return (
      <button disabled={busy} onClick={() => setDraft(item.content)}>
        Edit {item.kind}
      </button>
    );
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void save({
          action: "revise",
          id: item.id,
          revision: item.revision,
          content: draft,
        });
      }}
    >
      <label>
        Revised content
        <textarea value={draft} onChange={(e) => setDraft(e.target.value)} />
      </label>
      <button disabled={busy || draft === item.content || bytes(draft) > 32768}>
        Save changes
      </button>
      <button type="button" disabled={busy} onClick={() => setDraft(null)}>
        Discard edit
      </button>
    </form>
  );
}

export default function NamedWorkspace({ api, subject }) {
  const [rows, setRows] = useState([]),
    [item, setItem] = useState(null);
  const [team, setTeam] = useState(null);
  const [memoryAvailable, setMemoryAvailable] = useState(false);
  const [terminalInput, setTerminalInput] = useState("");
  const [kind, setKind] = useState("conversation"),
    [parent, setParent] = useState("");
  const [title, setTitle] = useState(""),
    [content, setContent] = useState("");
  const [upload, setUpload] = useState(null);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const key =
    "netclaw.workspace.pending." + api.referenceAudience + "." + subject;
  const drafts = useRef(new Map());
  function references() {
    const raw = sessionStorage.getItem(key);
    if (!raw) return [];
    const items = JSON.parse(raw);
    if (
      !Array.isArray(items) ||
      items.length > 16 ||
      items.some((id) => !uuid.test(id))
    )
      throw Error("Invalid workspace recovery references.");
    return items;
  }
  const [pending, setPending] = useState(references);
  const alive = useRef(false),
    lock = useRef(false);
  const call = (command) => api.workspace(subject, command);
  async function run(work) {
    if (lock.current || !alive.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (e) {
      if (alive.current) {
        setItem(null);
        setRows([]);
        setMemoryAvailable(false);
        setTeam(null);
        setError(e.message);
      }
    } finally {
      lock.current = false;
      if (alive.current) setBusy(false);
    }
  }
  async function refresh() {
    const { items, personalMemory, teamKnowledge } = await call();
    if (
      !Array.isArray(items) ||
      items.some(
        (v) =>
          !v ||
          !uuid.test(v.id) ||
          typeof v.title !== "string" ||
          typeof v.kind !== "string" ||
          typeof v.state !== "string",
      )
    )
      throw Error("Invalid workspace directory.");
    if (alive.current) {
      setRows(items);
      setTeam(teamKnowledge?.schema === 1 ? teamKnowledge : null);
      setMemoryAvailable(personalMemory?.schema === 1);
    }
  }
  async function read(id) {
    const result = await call({ action: "read", id });
    if (result.item?.id !== id || typeof result.item.content !== "string")
      throw Error("Invalid workspace item.");
    if (alive.current) setItem(result.item);
  }
  function remember(nonce, add) {
    const saved = references().filter((id) => id !== nonce);
    if (add) {
      if (saved.length >= 16)
        throw Error(
          "Check a previous workspace request before starting another.",
        );
      saved.push(nonce);
    } else drafts.current.delete(nonce);
    if (saved.length) sessionStorage.setItem(key, JSON.stringify(saved));
    else sessionStorage.removeItem(key);
    if (alive.current) setPending(saved);
  }
  async function mutate(intent, nonce = crypto.randomUUID()) {
    remember(nonce, true);
    drafts.current.set(nonce, intent);
    try {
      const result = await call({ ...intent, nonce });
      if (!uuid.test(result.id))
        throw Error("The Border did not confirm this request.");
      remember(nonce, false);
      if (alive.current && intent.action === "create") {
        setTitle("");
        setContent("");
        setUpload(null);
        if (kind === "conversation") setParent(result.id);
      }
      await refresh();
      await read(result.id);
    } catch (e) {
      if (e.workspaceNotSubmitted) remember(nonce, false);
      throw e;
    }
  }
  useEffect(() => {
    alive.current = true;
    void run(refresh);
    const timer = setInterval(() => {
      if (!document.hidden && !lock.current) void run(refresh);
    }, 15000);
    return () => {
      alive.current = false;
      clearInterval(timer);
    };
  }, [api, subject]);
  const conversations = rows.filter((row) => row.kind === "conversation");
  return (
    <section className="panel" aria-label="Private workspace">
      <h2>Private workspace <ScopeBadge source="workspace" /></h2>
      <p className="muted">Conversations, Canvas and terminals here are yours alone. Team knowledge below is shared.</p>
      {team && <TeamKnowledge suggestionCount={team.suggestionCount} key={subject + api.referenceAudience} api={api} subject={subject} />}
      {memoryAvailable && <PersonalMemory key={subject} api={api} subject={subject} />}
      {error && <p role="alert">{error}</p>}
      <button disabled={busy} onClick={() => run(refresh)}>
        Refresh workspace
      </button>
      {pending.map((nonce) => (
        <div key={nonce}>
          <p>Request {nonce.slice(0, 8)} awaits confirmation.</p>
          <button
            disabled={busy}
            onClick={() =>
              run(async () => {
                const result = await call({ action: "lookup", nonce });
                if (!uuid.test(result.id))
                  throw Error("The request is still unconfirmed.");
                remember(nonce, false);
                await refresh();
                await read(result.id);
              })
            }
          >
            Check previous request
          </button>
          {drafts.current.has(nonce) && (
            <button
              disabled={busy}
              onClick={() =>
                run(() => mutate(drafts.current.get(nonce), nonce))
              }
            >
              Retry original request
            </button>
          )}
        </div>
      ))}
      <ul>
        {rows.map((row) => (
          <li key={row.id}>
            <button
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await read(row.id);
                  if (alive.current && row.kind === "conversation")
                    setParent(row.id);
                  else if (
                    alive.current &&
                    conversations.some((c) => c.id === row.parent)
                  )
                    setParent(row.parent);
                })
              }
            >
              {row.title}
            </button>{" "}
            · {row.kind} · {row.state} <ScopeBadge source="workspace" />
          </li>
        ))}
      </ul>
      {item && (
        <article>
          <h3>{item.title} <ScopeBadge source="workspace" /></h3>
          {rows.some((r) => r.parent === item.id) && (
            <nav aria-label="Related workspace items">
              {rows
                .filter((r) => r.parent === item.id)
                .map((r) => (
                  <button
                    disabled={busy}
                    key={r.id}
                    onClick={() => run(() => read(r.id))}
                  >
                    Open {r.kind} · {r.title}
                  </button>
                ))}
            </nav>
          )}
          {item.encoding === "base64" ? (
            <p>{atob(item.content).length} bytes · binary file</p>
          ) : item.kind === "canvas" ? (
            <WorkspaceCanvas content={item.content} />
          ) : (
            <pre>{item.content}</pre>
          )}
          {["file", "canvas"].includes(item.kind) &&
            !item.encoding &&
            uuid.test(item.revision) && (
              <WorkspaceEditor
                key={item.id + item.revision}
                item={item}
                busy={busy || pending.length >= 16}
                save={(command) => run(() => mutate(command))}
              />
            )}
          {["running", "unknown", "cancel_requested", "admitted"].includes(
            item.state,
          ) && (
            <button
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await read(item.id);
                  await refresh();
                })
              }
            >
              Check request status
            </button>
          )}
          {item.kind === "terminal" && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const command = terminalInput;
                setTerminalInput("");
                void run(() =>
                  mutate({ action: "input", id: item.id, content: command }),
                );
              }}
            >
              <label>
                Read-only terminal command
                <input
                  value={terminalInput}
                  maxLength={2048}
                  onChange={(e) => setTerminalInput(e.target.value)}
                />
              </label>
              <button
                disabled={
                  busy ||
                  pending.length >= 16 ||
                  !terminalInput.trim() ||
                  bytes(terminalInput) > 2048
                }
              >
                Send command
              </button>
            </form>
          )}
          {item.kind === "file" && (
            <button
              disabled={busy}
              onClick={() =>
                run(async () => {
                  const { item: fresh } = await call({
                    action: "read",
                    id: item.id,
                  });
                  if (
                    !alive.current ||
                    fresh?.id !== item.id ||
                    fresh.kind !== "file"
                  )
                    return;
                  const data =
                    fresh.encoding === "base64"
                      ? Uint8Array.from(atob(fresh.content), (c) =>
                          c.charCodeAt(0),
                        )
                      : fresh.content;
                  const href = URL.createObjectURL(
                    new Blob([data], { type: "application/octet-stream" }),
                  );
                  const link = document.createElement("a");
                  link.href = href;
                  link.download = (fresh.title || "file").replace(
                    /[^\w.-]/g,
                    "_",
                  );
                  link.click();
                  setTimeout(() => URL.revokeObjectURL(href), 1000);
                })
              }
            >
              Download file
            </button>
          )}
          {item.kind === "job" &&
            ["admitted", "running"].includes(item.state) && (
              <button
                disabled={busy || pending.length >= 16}
                onClick={() =>
                  run(() => mutate({ action: "cancel", id: item.id }))
                }
              >
                Request cancellation
              </button>
            )}
        </article>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (pending.length < 16)
            void run(() =>
              mutate({
                action: "create",
                kind,
                parent: kind === "conversation" ? null : parent,
                title: title.trim(),
                ...(kind === "file" && upload ? upload : { content }),
              }),
            );
        }}
      >
        <label>
          Item type
          <select
            value={kind}
            onChange={(e) => {
              setUpload(null);
              setKind(e.target.value);
            }}
          >
            {kinds.map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </label>
        {kind !== "conversation" && (
          <label>
            Conversation
            <select value={parent} onChange={(e) => setParent(e.target.value)}>
              <option value="">Select a conversation</option>
              {conversations.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
          </label>
        )}
        {kind === "file" && (
          <label>
            Choose file
            <input
              type="file"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                setUpload(null);
                setContent("");
                setTitle("");
                if (file)
                  void run(async () => {
                    if (file.size > 32768)
                      throw Error(
                        "Select a text file up to 32 KiB or a binary file up to 24 KiB.",
                      );
                    const value = fileValue(await file.arrayBuffer());
                    if (alive.current) {
                      setTitle(file.name.replace(/^.*[\\/]/, ""));
                      setUpload(value);
                    }
                  });
              }}
            />
          </label>
        )}
        <label>
          Title
          <input
            required
            maxLength={160}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        {kind === "canvas" && (
          <p>
            Use one note per line. Connect two nodes with source → destination.
          </p>
        )}
        {!upload && (
          <label>
            Content
            <textarea
              value={content}
              onChange={(e) => setContent(e.target.value)}
            />
          </label>
        )}
        <button
          disabled={
            busy ||
            pending.length >= 16 ||
            !title.trim() ||
            bytes(content) >
              (["job", "message", "terminal"].includes(kind) ? 16384 : 32768) ||
            (kind !== "conversation" && !parent)
          }
        >
          Create {kind}
        </button>
      </form>
    </section>
  );
}
