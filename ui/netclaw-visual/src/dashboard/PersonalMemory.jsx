import React, { useCallback, useEffect, useRef, useState } from "react";
import { ScopeBadge } from "./IdentityBar.jsx";

const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const bytes = value => new TextEncoder().encode(value).length;
function records(response) {
  if (!Array.isArray(response?.memories) || response.memories.some(row =>
    !row || !uuid.test(row.id) || !uuid.test(row.revision) || !uuid.test(row.conversation) ||
    !Number.isSafeInteger(row.created) || !Number.isSafeInteger(row.expires) || row.expires <= row.created ||
    typeof row.content !== "string" || bytes(row.content) > 2048)) throw Error("Invalid personal memory response.");
  return response.memories.filter(row => row.expires > Date.now()).map(
    ({id, revision, conversation, content, created, expires}) => ({id, revision, conversation, content, created, expires})
  );
}

export default function PersonalMemory({ api, subject }) {
  const [open, setOpen] = useState(false), [rows, setRows] = useState([]);
  const [query, setQuery] = useState(""), [draft, setDraft] = useState(null);
  const [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const alive = useRef(false), lock = useRef(false), search = useRef("");
  const call = useCallback(body => api.workspace(subject, body), [api, subject]);

  const refresh = useCallback(async () => {
    const query = search.current;
    const current = records(await call(query ? {action: "memory_search", query} : {action: "memory_list"}));
    if (!alive.current) return;
    setRows(current);
    setDraft(edit => edit && current.some(row => row.id === edit.id && row.revision === edit.revision) ? edit : null);
  }, [call]);

  const run = useCallback(async work => {
    if (lock.current || !alive.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try { await work(); }
    catch (failure) {
      if (alive.current) {
        setRows([]); setDraft(null); setError(failure.message || "Personal memory is unavailable.");
      }
    } finally {
      lock.current = false;
      if (alive.current) setBusy(false);
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    if (open) void run(refresh);
    const timer = open && setInterval(() => void run(refresh), 15000);
    return () => { alive.current = false; clearInterval(timer); };
  }, [open, run, refresh]);

  useEffect(() => {
    if (!rows.length) return;
    const next = Math.min(...rows.map(row => row.expires));
    const timer = setTimeout(() => {
      const live = rows.filter(row => row.expires > Date.now());
      setRows(live);
      setDraft(edit => edit && live.some(row => row.id === edit.id) ? edit : null);
    }, Math.min(2147483647, Math.max(0, next - Date.now())));
    return () => clearTimeout(timer);
  }, [rows]);

  async function download() {
    const response = await call({action: "memory_export"});
    const memories = records(response);
    if (!alive.current) return;
    if (response.schemaVersion !== 1) throw Error("Unsupported personal memory export.");
    const url = URL.createObjectURL(new Blob([JSON.stringify({schemaVersion: 1, memories}, null, 2)], {type: "application/json"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = "netclaw-personal-memory.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <section aria-label="Personal memory">
    <button type="button" aria-expanded={open} disabled={busy} onClick={() => {
      setOpen(!open); setRows([]); setQuery(""); search.current = ""; setDraft(null); setError("");
    }}>Personal memory</button> <ScopeBadge source="memory" />
    {open && <>
      <p>Findings saved from your conversations. Only you can access them.</p>
      <form onSubmit={event => { event.preventDefault(); search.current = query.trim(); void run(refresh); }}>
        <label>Search personal memory <input value={query} onChange={event => setQuery(event.target.value)} /></label>
        <button disabled={busy || bytes(query) > 1024}>Search</button>
        {search.current && <button type="button" disabled={busy} onClick={() => {
          search.current = ""; setQuery(""); void run(refresh);
        }}>Show all</button>}
      </form>
      <button type="button" disabled={busy} onClick={() => void run(download)}>Export personal memory</button>
      {error && <p role="alert">{error}</p>}
      {!busy && !error && !rows.length && <p>{search.current ? "No matching memories." : "No saved memories."}</p>}
      <ul>{rows.map(row => <li key={row.id}>
        <p>{row.content}</p><small>Saved {new Date(row.created).toLocaleString()} · Expires {new Date(row.expires).toLocaleString()}</small>
        {draft?.id === row.id ? <form onSubmit={event => {
          event.preventDefault(); void run(async () => {
            await call({action: "memory_correct", id: row.id, revision: draft.revision, content: draft.content});
            if (alive.current) setDraft(null);
            await refresh();
          });
        }}>
          <label>Corrected memory <textarea value={draft.content} onChange={event => setDraft({...draft, content: event.target.value})} /></label>
          <button disabled={busy || !draft.content.trim() || bytes(draft.content) > 2048}>Save correction</button>
          <button type="button" disabled={busy} onClick={() => setDraft(null)}>Cancel edit</button>
        </form> : <button type="button" disabled={busy} onClick={() => setDraft({...row})}>Correct memory</button>}
        <button type="button" disabled={busy} onClick={() => void run(async () => {
          await call({action: "memory_erase", id: row.id, revision: row.revision});
          await refresh();
        })}>Erase memory</button>
      </li>)}</ul>
    </>}
  </section>;
}
