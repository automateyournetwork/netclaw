import React, { useEffect, useRef, useState } from 'react';
import { ScopeBadge } from './IdentityBar.jsx';

const types = [
  'topology',
  'inventory',
  'dependency',
  'procedure',
  'root_cause',
  'solution',
  'workaround',
  'standard',
  'incident',
];
const when = (ms) => (Number.isSafeInteger(ms) ? new Date(ms).toLocaleString() : 'Pending');
function Provenance({ entry }) {
  return (
    <dl>
      <dt>Source reference</dt>
      <dd>{entry.source}</dd>
      <dt>Author</dt>
      <dd>
        {entry.author} · {when(entry.created || entry.sourceAt)}
      </dd>
      {entry.reviewed && (
        <>
          <dt>Reviewer</dt>
          <dd>
            {entry.reviewer} · {when(entry.reviewed)}
          </dd>
        </>
      )}
      <dt>Affected devices</dt>
      <dd>{entry.devices.join(', ') || 'None linked'}</dd>
      <dt>Technologies</dt>
      <dd>{entry.technologies.join(', ') || 'None specified'}</dd>
      <dt>Confidence</dt>
      <dd>{entry.confidence}</dd>
      <dt>Verification profile</dt>
      <dd>{entry.profile || 'Historical reference only'}</dd>
      {entry.evidenceKind && (
        <>
          <dt>Evidence</dt>
          <dd>{entry.evidenceKind}</dd>
        </>
      )}
      {entry.supersedes && (
        <>
          <dt>Supersedes</dt>
          <dd>{entry.supersedes}</dd>
        </>
      )}
    </dl>
  );
}

export default function TeamKnowledge({ api, subject, suggestionCount }) {
  const [open, setOpen] = useState(false),
    [memories, setMemories] = useState([]),
    [query, setQuery] = useState('');
  const [records, setRecords] = useState(null),
    [draft, setDraft] = useState(null),
    [preview, setPreview] = useState(null);
  const [verified, setVerified] = useState(null),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState('');
  const alive = useRef(false),
    lock = useRef(false);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  useEffect(() => {
    const expires = Math.min(...memories.map((r) => r.expires), draft?.row.expires ?? Infinity);
    if (!Number.isFinite(expires)) return;
    const timer = setTimeout(
      () => {
        setMemories((rows) => rows.filter((r) => r.expires > Date.now()));
        if (draft && draft.row.expires <= Date.now()) {
          setDraft(null);
          setPreview(null);
        }
      },
      Math.max(0, Math.min(2147483647, expires - Date.now())),
    );
    return () => clearTimeout(timer);
  }, [memories, draft]);
  // Clear private UI immediately if the installation or named session changes.
  const call = (body) => api.workspace(subject, body);
  function clear() {
    setMemories([]);
    setRecords(null);
    setDraft(null);
    setPreview(null);
    setVerified(null);
    setMessage('');
  }
  async function run(fn) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setMessage('');
    setVerified(null);
    try {
      await fn();
    } catch (e) {
      if (alive.current) {
        clear();
        setMessage(e.message || 'Team knowledge unavailable.');
      }
    } finally {
      lock.current = false;
      if (alive.current) setBusy(false);
    }
  }
  async function listing(inbox) {
    const { entries } = await call(
      inbox ? { action: 'knowledge_inbox' } : { action: 'knowledge_search', query },
    );
    if (alive.current) {
      clear();
      setRecords({ inbox, entries });
    }
  }
  function start(row) {
    setDraft({
      row,
      entry: {
        kind: 'incident',
        title: '',
        summary: row.content,
        recommendation: '',
        technologies: '',
        profile: '',
        confidence: 'medium',
        supersedes: '',
      },
    });
    setPreview(null);
    setRecords(null);
  }
  function edit(key, value) {
    setDraft({ ...draft, entry: { ...draft.entry, [key]: value } });
    setPreview(null);
  }
  function projection() {
    return {
      memoryId: draft.row.id,
      memoryRevision: draft.row.revision,
      entry: {
        ...draft.entry,
        technologies: draft.entry.technologies
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
        supersedes: draft.entry.supersedes || null,
      },
    };
  }
  const entry = draft?.entry;
  return (
    <section aria-label="Team knowledge">
      <ScopeBadge source="knowledge" />{' '}
      <button
        type="button"
        aria-expanded={open}
        onClick={() => {
          clear();
          setOpen(!open);
        }}
        disabled={busy}
      >
        Team knowledge
      </button>
      {!open && suggestionCount > 0 && (
        <small>
          {' '}
          {suggestionCount} private {suggestionCount === 1 ? 'finding may' : 'findings may'} be useful to the
          team.
        </small>
      )}
      {open && (
        <fieldset disabled={busy}>
          <legend>Reviewed team findings</legend>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void run(() => listing(false));
            }}
          >
            <label>
              Search team knowledge{' '}
              <input value={query} maxLength={512} onChange={(e) => setQuery(e.target.value)} />
            </label>
            <button>Search findings</button>
          </form>
          <button
            type="button"
            onClick={() =>
              void run(async () => {
                const { memories } = await call({ action: 'knowledge_suggestions' });
                if (alive.current) {
                  clear();
                  setMemories(memories);
                  if (!memories.length) setMessage('No reusable personal findings.');
                }
              })
            }
          >
            Suggest from personal memory
          </button>
          <button
            type="button"
            onClick={() =>
              void run(async () => {
                const { memories } = await call({ action: 'memory_list' });
                if (alive.current) {
                  clear();
                  setMemories(memories);
                  if (!memories.length) setMessage('No saved personal memories.');
                }
              })
            }
          >
            Choose personal memory
          </button>
          <button type="button" onClick={() => void run(() => listing(true))}>
            Review inbox
          </button>
          <p role="status">{message}</p>
          {!draft &&
            memories.map((row) => (
              <div key={row.id}>
                <p>{row.content}</p>
                <button type="button" onClick={() => start(row)}>
                  Draft team finding
                </button>
              </div>
            ))}
          {draft && !preview && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void run(async () => {
                  const response = await call({ action: 'knowledge_preview', ...projection() });
                  if (alive.current && draft.row.expires > Date.now()) setPreview(response);
                });
              }}
            >
              <h3>Private draft <ScopeBadge source="memory" /></h3>
              <label>
                Entry type{' '}
                <select value={entry.kind} onChange={(e) => edit('kind', e.target.value)}>
                  {types.map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
              <label>
                Title{' '}
                <input
                  required
                  maxLength={160}
                  value={entry.title}
                  onChange={(e) => edit('title', e.target.value)}
                />
              </label>
              <label>
                Finding{' '}
                <textarea required value={entry.summary} onChange={(e) => edit('summary', e.target.value)} />
              </label>
              <label>
                Recommendation{' '}
                <textarea
                  value={entry.recommendation}
                  onChange={(e) => edit('recommendation', e.target.value)}
                />
              </label>
              <label>
                Technologies (comma separated){' '}
                <input value={entry.technologies} onChange={(e) => edit('technologies', e.target.value)} />
              </label>
              <label>
                Verification profile{' '}
                <input value={entry.profile} onChange={(e) => edit('profile', e.target.value)} />
              </label>
              <label>
                Confidence{' '}
                <select value={entry.confidence} onChange={(e) => edit('confidence', e.target.value)}>
                  {['low', 'medium', 'high'].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                Supersedes entry ID{' '}
                <input value={entry.supersedes} onChange={(e) => edit('supersedes', e.target.value)} />
              </label>
              <button>Preview for team</button>{' '}
              <button type="button" onClick={() => setDraft(null)}>
                Discard draft
              </button>
            </form>
          )}
          {preview && (
            <article>
              <h3>{preview.entry.title}</h3>
              <p>
                {preview.entry.kind} · Audience {preview.audience}
              </p>
              <p>{preview.entry.summary}</p>
              <p>{preview.entry.recommendation}</p>
              <Provenance entry={{ ...preview, ...preview.entry }} />
              <p>Revision {preview.digest}</p>
              <button
                type="button"
                onClick={() =>
                  void run(async () => {
                    const response = await call({
                      action: 'knowledge_confirm',
                      ...projection(),
                      id: preview.id,
                      digest: preview.digest,
                    });
                    if (alive.current) {
                      clear();
                      setMessage('Submitted for independent review · ' + response.id);
                    }
                  })
                }
              >
                Confirm this revision for review
              </button>{' '}
              <button type="button" onClick={() => setPreview(null)}>
                Back to draft
              </button>
            </article>
          )}
          {records && !records.entries.length && (
            <p>{records.inbox ? 'No findings awaiting your review.' : 'No matching team findings.'}</p>
          )}
          {records?.entries.map((row) => (
            <article key={row.id}>
              <h3>{row.title} <ScopeBadge source={row.state === 'approved' ? 'knowledge' : 'suggestion'} /></h3>
              <p>
                {row.kind} · {row.state}
                {row.stale ? ' · Stale' : ''}
              </p>
              <p>{row.reason}</p>
              <p>{row.summary}</p>
              <Provenance entry={row} />
              <p>Entry {row.id}</p>
              {row.duplicates.length > 0 && <p>Possible duplicate of {row.duplicates.join(', ')}</p>}
              {records.inbox ? (
                <>
                  <p>{row.recommendation}</p>
                  <p>Revision {row.digest}</p>
                  {['approve', 'reject'].map((decision) => (
                    <button
                      key={decision}
                      type="button"
                      onClick={() =>
                        void run(async () => {
                          await call({ action: 'knowledge_decide', id: row.id, digest: row.digest, decision });
                          await listing(true);
                        })
                      }
                    >
                      {decision === 'approve' ? 'Approve publication' : 'Reject publication'}
                    </button>
                  ))}
                </>
              ) : (
                row.state === 'approved' && (
                  <button
                    type="button"
                    onClick={() =>
                      void run(async () => {
                        const result = await call({
                          action: 'knowledge_verify',
                          id: row.id,
                          digest: row.digest,
                        });
                        if (alive.current) setVerified({ id: row.id, ...result });
                      })
                    }
                  >
                    Verify applicability
                  </button>
                )
              )}
              {row.canExport && (
                <button
                  type="button"
                  onClick={() =>
                    void run(async () => {
                      const card = await call({ action: 'knowledge_card', id: row.id, digest: row.digest });
                      if (!alive.current) return;
                      const url = URL.createObjectURL(
                        new Blob([JSON.stringify(card, null, 2) + '\n'], { type: 'application/json' }),
                      );
                      const link = document.createElement('a');
                      link.href = url;
                      link.download = 'reviewed-team-card-' + row.id + '.json';
                      link.click();
                      setTimeout(() => URL.revokeObjectURL(url), 1000);
                      setMessage('Card metadata exported for operator-selected ingestion.');
                    })
                  }
                >
                  Export metadata for a knowledge card
                </button>
              )}
              {row.canExport && (
                <button
                  type="button"
                  onClick={() =>
                    void run(async () => {
                      // Administrators only; the authority checks `administer` again (spec 209 T039).
                      await call({ action: 'knowledge_delete', id: row.id, digest: row.digest });
                      setMessage('Team finding deleted.');
                      await listing(false);
                    })
                  }
                >
                  Delete this team finding
                </button>
              )}
              {verified?.id === row.id && (
                <p role="status">
                  {verified.evidenceKind && <>{verified.evidenceKind} · </>}
                  {verified.reason} · {when(verified.checkedAt)}
                  {verified.verified && <> · {verified.recommendation}</>}
                </p>
              )}
            </article>
          ))}
        </fieldset>
      )}
    </section>
  );
}
