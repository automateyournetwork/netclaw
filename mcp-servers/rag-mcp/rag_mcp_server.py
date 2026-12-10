#!/usr/bin/env python3
"""rag-mcp — NetClaw Agentic RAG Knowledge Base MCP server (Feature 062).

Fully offline, free, local document knowledge base:
- Ingestion: PDF/MD/HTML/TXT/JSON native; DOCX/XLSX/PPTX/VSDX via Python parsers;
  legacy DOC/XLS/PPT/VSD via LibreOffice-headless conversion fallback.
- Retrieval: hybrid dense (ChromaDB) + BM25 with reciprocal rank fusion and
  a local cross-encoder reranker; every result carries citation metadata.
- Snapshots: opt-in only, secret-scrubbed, timestamped, staleness-tagged.

Storage: ~/.openclaw/rag/ — completely separate from the Memory MCP's store
at ~/.openclaw/memory/ (GP-7 / FR-030). Transport: stdio (FastMCP).
"""

import json
import logging
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

sys.path.insert(0, str(Path(__file__).parent))

import config
from embeddings.embedder import Embedder, ModelsNotCachedError
from storage.bm25_store import BM25Store
from storage.chroma_store import ChromaStore
from storage.registry import Registry
from ingestion.path_policy import resolve_for_ingest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("rag-mcp")

# ---------------------------------------------------------------------
# Component wiring (config -> registry -> embedder -> stores)
# ---------------------------------------------------------------------
config.ensure_dirs()
log.info(f"rag-mcp starting with data directory: {config.DATA_DIR}")

registry = Registry(config.DB_PATH)
embedder = Embedder(config.EMBEDDING_MODEL)
chroma = ChromaStore(config.CHROMA_DIR)
bm25 = BM25Store(config.BM25_DIR)

# Startup integrity sweep: purge partial index entries of interrupted ingests.
for _row in registry.sweep_interrupted():
    log.warning(f"Sweeping interrupted ingestion: {_row['id']} ({_row['title']})")
    try:
        bm25_chunks = chroma.get_document_chunks(_row["collection"], _row["id"])
        bm25.remove_chunks(_row["collection"], [c["chunk_id"] for c in bm25_chunks])
    except Exception:
        log.exception("Could not purge interrupted BM25 entries for %s", _row["id"])
    chroma.delete_document(_row["collection"], _row["id"])

from functools import wraps
from fastmcp.utilities.async_utils import call_sync_fn_in_threadpool
from fastmcp_tasks import TasksExtension
from fastmcp import FastMCP  # noqa: E402

mcp = FastMCP("rag-mcp")
mcp.add_extension(TasksExtension(name="netclaw-rag-mcp", concurrency=1))


def _task_tool(fn):
    """Register a threaded MCP task while preserving the direct Python callable."""
    @wraps(fn)
    async def run(*args, **kwargs):
        return await call_sync_fn_in_threadpool(fn, *args, **kwargs)
    mcp.tool(task=True)(run)
    return fn



# ---------------------------------------------------------------------
# Response helpers (memory-mcp envelope convention)
# ---------------------------------------------------------------------
def success_response(data: Any, audit=None) -> Dict[str, Any]:
    result = {"success": True, "data": data, "error": None}
    if audit is not None:
        result["audit"] = audit
    return result


def error_response(code: str, message: str) -> Dict[str, Any]:
    return {"success": False, "data": None, "error": {"code": code, "message": message}}


def gait_log(operation: str, detail: str) -> Dict[str, Any]:
    """Record through the supported SDK; never imply an unavailable audit succeeded."""
    try:
        from gait.repo import GaitRepo
        from gait.schema import Turn

        repo = GaitRepo.discover()
        turn = Turn.v0(user_text=f"rag_{operation}",
                       assistant_text=detail, visibility="private")
        _, commit_id = repo.record_turn(turn, message=f"rag_{operation}")
        return {"status": "recorded", "commit": commit_id}
    except Exception as exc:
        log.warning("GAIT audit unavailable for rag_%s (%s)", operation, type(exc).__name__)
        return {"status": "unavailable", "reason": type(exc).__name__,
                "warning": "The data operation completed, but its GAIT event was not recorded. Do not repeat the data write solely to retry audit logging."}


# ---------------------------------------------------------------------
# Ingestion pipeline (single code path for Slack / HUD / URL — FR-005)
# ---------------------------------------------------------------------
import base64
import shutil
import time

from ingestion.chunker import chunk_document
from ingestion.parsers import IngestError, ParsedDocument, parse_file
from retrieval.hybrid import hybrid_retrieve
from retrieval.reranker import Reranker

reranker = Reranker(config.RERANKER_MODEL, enabled=config.RERANK_ENABLED)


def _example_question(title: str, doc_type: str) -> str:
    """Usage-teaching hook in the ingest confirmation (FR-048)."""
    templates = {
        "vendor": f'What are the prerequisites described in "{title}"?',
        "standard": f'What does "{title}" require?',
        "customer": f'What does our standard "{title}" say about maintenance windows?',
        "install-guide": f'What are the install steps in "{title}"?',
        "other": f'What does "{title}" cover?',
    }
    return templates.get(doc_type, templates["other"])


def _index_parsed_document(
    doc_id: str,
    parsed: ParsedDocument,
    collection: str,
    doc_type: str,
    source: str,
    kind: str = "document",
    extra_chunk_meta: Optional[Dict[str, Any]] = None,
) -> int:
    """Chunk -> embed -> commit to Chroma + BM25. Registry flip to 'ready'
    happens in the caller AFTER this returns (atomic commit point)."""
    registry.set_status(doc_id, "chunking")
    chunks = chunk_document(parsed, embedder.count_tokens)
    if not chunks:
        raise IngestError("PARSE_FAILED", f"No indexable content in '{parsed.title}'")

    registry.set_status(doc_id, "embedding")
    texts = [c.text for c in chunks]
    embeddings = embedder.embed_passages(texts)

    row = registry.get(doc_id)
    ids = [f"chunk_{doc_id}_{c.seq}" for c in chunks]
    metadatas = []
    for c in chunks:
        meta = {
            "document_id": doc_id,
            "title": parsed.title,
            "doc_type": doc_type,
            "source": source,
            "breadcrumb": c.breadcrumb,
            "section": c.section,
            "page": c.page,
            "ingest_ts": row["ingest_ts"],
            "atomic": c.atomic,
            "kind": kind,
        }
        if extra_chunk_meta:
            meta.update(extra_chunk_meta)
        metadatas.append(meta)

    chroma.add_chunks(collection, ids, embeddings, texts, metadatas)
    bm25.add(collection, [{"chunk_id": cid, "text": t} for cid, t in zip(ids, texts)])
    return len(chunks)


def _remove_document_from_indexes(doc_row: Dict[str, Any]) -> int:
    collection = doc_row["collection"]
    chunk_rows = chroma.get_document_chunks(collection, doc_row["id"])
    bm25.remove_chunks(collection, [c["chunk_id"] for c in chunk_rows])
    return chroma.delete_document(collection, doc_row["id"])


def _failed_ingest(doc_id: str, code: str, message: str) -> Dict[str, Any]:
    try:
        _remove_document_from_indexes(registry.get(doc_id))
    except Exception:
        log.exception("Could not purge failed ingest indexes for %s", doc_id)
    registry.set_status(doc_id, "error", error=message)
    return error_response(code, message)


def _do_ingest(
    file_path: str,
    doc_type: str = "other",
    title: Optional[str] = None,
    version: Optional[str] = None,
    source: Optional[str] = None,
    *,
    _replace_id: Optional[str] = None,
) -> Dict[str, Any]:
    path = Path(file_path).expanduser()
    if doc_type not in config.DOC_TYPES:
        doc_type = "other"
    real, refusal = resolve_for_ingest(path, config.DATA_DIR)
    if refusal:
        return error_response(
            "PATH_REFUSED",
            f"Refusing to ingest {path.name}: {refusal}. Copy the document to an "
            "ordinary folder if it is genuinely meant for the knowledge base.")
    if real is not None:
        path = real  # parse exactly the fully resolved path that was judged

    try:
        parsed = parse_file(path, config.MAX_DOC_MB, config.MAX_DOC_PAGES)
    except IngestError as exc:
        return error_response(exc.code, exc.message)
    if title:
        parsed.title = title
    src = source or path.name

    # Dedupe: identical content hash is a no-op (FR-007)
    existing = registry.find_by_hash(parsed.content_hash)
    if existing and existing["ingest_status"] == "ready" and _replace_id is None:
        return success_response(
            {
                "document_id": existing["id"],
                "title": existing["title"],
                "doc_type": existing["doc_type"],
                "source": existing["source"],
                "page_count": existing["page_count"],
                "chunk_count": existing["chunk_count"],
                "collection": existing["collection"],
                "ingest_ts": existing["ingest_ts"],
                "deduplicated": True,
                "reindexed": False,
                "message": f'"{existing["title"]}" is already indexed (identical content).',
            }
        )

    # Stage replacements under a new ID. The last ready version must remain
    # available if parsing, embedding, copying or index persistence fails.
    prior = registry.get(_replace_id) if _replace_id else registry.find_by_title(parsed.title)
    reindexed = bool(prior and (_replace_id or prior["content_hash"] != parsed.content_hash))
    retiring = {row['id']: row for row in (prior if reindexed else None, existing)
                if row is not None}

    doc_id = registry.new_document(
        kind="document",
        title=parsed.title,
        source=src,
        doc_type=doc_type,
        content_hash="staging:" + uuid.uuid4().hex,
        collection=config.DOCUMENTS_COLLECTION,
        version=version,
    )
    try:
        registry.set_status(doc_id, "parsing")
        # Retain the original for rag_reindex (FR-052)
        retained_dir = config.SOURCES_DIR / doc_id
        retained_dir.mkdir(parents=True, exist_ok=True)
        retained_path = retained_dir / path.name
        shutil.copy2(path, retained_path)
        registry.set_source_path(doc_id, str(retained_path))

        chunk_count = _index_parsed_document(
            doc_id, parsed, config.DOCUMENTS_COLLECTION, doc_type, src
        )
        registry.finalize(doc_id, chunk_count=chunk_count, page_count=parsed.page_count,
                          content_hash=parsed.content_hash, replace_ids=tuple(retiring))
    except ModelsNotCachedError as exc:
        return _failed_ingest(doc_id, "MODELS_NOT_CACHED", str(exc))
    except IngestError as exc:
        return _failed_ingest(doc_id, exc.code, exc.message)
    except Exception as exc:
        return _failed_ingest(doc_id, "PARSE_FAILED", str(exc))

    cleanup_pending = []
    for old in retiring.values():
        try:
            _remove_document_from_indexes(old)
            if old.get("source_path"):
                shutil.rmtree(Path(old["source_path"]).parent, ignore_errors=True)
        except Exception:
            cleanup_pending.append(old['id'])
            log.exception("Replacement ready; prior index cleanup pending for %s", old['id'])

    action = "re-indexed (replaced prior version)" if reindexed else "ingested"
    audit = gait_log(
        "ingest",
        f"{action} '{parsed.title}' ({doc_type}, {chunk_count} chunks) from {src} "
        f"— user-supplied knowledge for the RAG store",
    )
    return success_response(
        {
            "document_id": doc_id,
            "cleanup_pending": cleanup_pending,
            "title": parsed.title,
            "doc_type": doc_type,
            "source": src,
            "page_count": parsed.page_count,
            "chunk_count": chunk_count,
            "collection": config.DOCUMENTS_COLLECTION,
            "ingest_ts": registry.get(doc_id)["ingest_ts"],
            "deduplicated": False,
            "reindexed": reindexed,
            "example_question": _example_question(parsed.title, doc_type),
        },
        audit=audit,
    )


# ---------------------------------------------------------------------
# Tools: ingestion (FR-001–FR-009)
# ---------------------------------------------------------------------
@mcp.tool()
def rag_ingest(
    file_path: str,
    doc_type: str = "other",
    title: Optional[str] = None,
    version: Optional[str] = None,
    source: Optional[str] = None,
) -> Dict[str, Any]:
    """Ingest a document file (PDF/MD/HTML/TXT/JSON/DOCX/XLSX/PPTX/VSDX, plus legacy
    DOC/XLS/PPT/VSD via LibreOffice) into the knowledge base. doc_type is one of
    vendor|standard|customer|install-guide|other."""
    return _do_ingest(file_path, doc_type, title, version, source)


def _do_ingest_base64(
    filename: str,
    content_base64: str,
    doc_type: str = "other",
    title: Optional[str] = None,
    version: Optional[str] = None,
) -> Dict[str, Any]:
    safe_name = Path(filename).name
    if not safe_name or safe_name in (".", "..") or "\x00" in safe_name:
        return error_response("PARSE_FAILED", "A document filename is required")
    max_bytes = int(config.MAX_DOC_MB * 1024 * 1024)
    if len(content_base64) > 4 * ((max_bytes + 2) // 3):
        return error_response("DOC_TOO_LARGE", "Attachment exceeds the document size limit")
    try:
        content = base64.b64decode(content_base64, validate=True)
    except (ValueError, TypeError):
        return error_response("PARSE_FAILED", "Invalid base64 attachment")
    if len(content) > max_bytes:
        return error_response("DOC_TOO_LARGE", "Attachment exceeds the document size limit")
    with tempfile.TemporaryDirectory(prefix="attachment-", dir=config.INTAKE_DIR) as staging:
        intake_path = Path(staging) / safe_name
        intake_path.write_bytes(content)
        return _do_ingest(
            str(intake_path), doc_type, title, version, source="slack:attachment"
        )


@mcp.tool()
def rag_ingest_base64(
    filename: str,
    content_base64: str,
    doc_type: str = "other",
    title: Optional[str] = None,
    version: Optional[str] = None,
) -> Dict[str, Any]:
    """Ingest a document supplied as base64 (Slack attachment path). Decodes into
    the intake directory then runs the standard ingestion pipeline."""
    return _do_ingest_base64(filename, content_base64, doc_type, title, version)


# ---------------------------------------------------------------------
# URL ingestion — two-phase with structural crawl-confirmation gate (FR-004)
# ---------------------------------------------------------------------
from ingestion.url_fetcher import (
    FetchError,
    discover_links,
    fetch,
    filename_for_url,
    preview_html,
    scope_token,
    verify_scope_token,
)


def _ingest_fetched(url: str, content: bytes, content_type: str, doc_type: str, title: Optional[str]) -> Dict[str, Any]:
    fname = filename_for_url(url, content_type)
    with tempfile.TemporaryDirectory(prefix="url-", dir=config.INTAKE_DIR) as staging:
        intake_path = Path(staging) / fname
        if intake_path.resolve().parent != Path(staging).resolve():
            return error_response("PARSE_FAILED", "Refusing an intake filename outside staging")
        intake_path.write_bytes(content)
        return _do_ingest(str(intake_path), doc_type, title, source=url)


def _do_ingest_url(
    url: str,
    mode: str = "preview",
    include_linked: bool = False,
    scope_token_value: Optional[str] = None,
    doc_type: str = "other",
    title: Optional[str] = None,
    verify_ssl: bool = True,
) -> Dict[str, Any]:
    try:
        content, content_type = fetch(url, max_bytes=config.MAX_DOC_MB * 1024 * 1024, verify_ssl=verify_ssl)
    except FetchError as exc:
        return error_response("FETCH_FAILED", exc.message)

    is_html = content_type == "text/html" or (
        not content_type and content.lstrip()[:1] == b"<"
    )

    if mode == "preview":
        if not is_html:
            return success_response(
                {
                    "url": url,
                    "title": Path(url).name,
                    "content_type": content_type,
                    "linked_pages": [],
                    "truncated": False,
                    "scope_token": scope_token(url, []),
                    "message": "Non-HTML content — single-document ingest only.",
                }
            )
        html = content.decode("utf-8", errors="replace")
        links = preview_html(html, url, config.CRAWL_MAX_PAGES)
        linked_urls = [p["url"] for p in links["linked_pages"]]
        return success_response(
            {
                "url": url,
                **links,
                "content_type": content_type,
                "scope_token": scope_token(url, linked_urls),
            }
        )

    if mode != "ingest":
        return error_response("PARSE_FAILED", f"Unknown mode '{mode}' — use preview|ingest.")

    linked_urls = []
    if include_linked:
        if not is_html:
            return error_response(
                "SCOPE_TOKEN_INVALID", "include_linked requires an HTML page with links."
            )
        html = content.decode("utf-8", errors="replace")
        links = discover_links(html, url, config.CRAWL_MAX_PAGES)
        linked_urls = [p["url"] for p in links["linked_pages"]]
        if not verify_scope_token(scope_token_value or "", url, linked_urls):
            return error_response(
                "SCOPE_TOKEN_INVALID",
                "Linked-page ingestion requires the scope_token from a preceding "
                "preview of this exact URL (confirm scope with the user, then echo "
                "the token). Run mode='preview' first.",
            )
    # No persistent ingestion may precede successful scope validation.
    results = [_ingest_fetched(url, content, content_type, doc_type, title)]
    for page_url in linked_urls:
        try:
            page_content, page_type = fetch(page_url, max_bytes=config.MAX_DOC_MB * 1024 * 1024, verify_ssl=verify_ssl)
            results.append(
                _ingest_fetched(page_url, page_content, page_type, doc_type, None)
            )
        except FetchError as exc:
            results.append(error_response("FETCH_FAILED", exc.message))

    ok = sum(1 for r in results if r.get("success"))
    audit = gait_log(
        "ingest_url",
        f"ingested {ok}/{len(results)} page(s) from {url} "
        f"(depth-1={'yes' if include_linked else 'no'}, user-confirmed scope)",
    )
    return success_response({"pages": results, "ingested": ok, "failed": len(results) - ok}, audit=audit)


@mcp.tool()
def rag_ingest_url(
    url: str,
    mode: str = "preview",
    include_linked: bool = False,
    scope_token: Optional[str] = None,
    doc_type: str = "other",
    title: Optional[str] = None,
    verify_ssl: bool = True,
) -> Dict[str, Any]:
    """Two-phase URL ingestion. mode='preview' returns the page title, same-domain
    depth-1 linked pages, and a scope_token — no ingestion. After the user confirms
    scope, call mode='ingest' (echoing scope_token when include_linked=true). TLS verification defaults to true.
    For an explicitly trusted self-signed endpoint, verify_ssl=false disables
    verification for this call and refuses redirects."""
    return _do_ingest_url(url, mode, include_linked, scope_token, doc_type, title, verify_ssl)


# ---------------------------------------------------------------------
# Search (v1 dense leg; hybrid + rerank layered on in retrieval/)
# ---------------------------------------------------------------------
def _format_citation(meta: Dict[str, Any]) -> str:
    """User-visible citation (FR-044). Chunk IDs are log-only."""
    parts = [meta.get("title", "Unknown")]
    if meta.get("section"):
        parts.append(f"§{meta['section']}")
    if meta.get("page"):
        parts.append(f"p.{meta['page']}")
    ingested = (meta.get("ingest_ts") or "")[:10]
    return f"[{' '.join(str(p) for p in parts)} — ingested {ingested}]"


def _result_from_hit(hit: Dict[str, Any], low_confidence: bool) -> Dict[str, Any]:
    meta = hit["metadata"]
    result = {
        "chunk_text": hit["text"],
        "score": hit["score"],
        "chunk_id": hit["chunk_id"],
        "title": meta.get("title"),
        "doc_type": meta.get("doc_type"),
        "section": meta.get("section"),
        "page": meta.get("page"),
        "ingest_ts": meta.get("ingest_ts"),
        "low_confidence": low_confidence,
        "citation": _format_citation(meta),
    }
    if meta.get("kind") == "snapshot":
        # Staleness is always visible and must be surfaced verbatim (FR-027/FR-046)
        result["capture_ts"] = meta.get("capture_ts")
        result["age_human"] = _age_human(meta.get("capture_ts"))
        result["device"] = meta.get("device")
        result["command"] = meta.get("command")
        result["staleness_notice"] = (
            f"{result['age_human']} — live state is available via MCP tools."
            if result["age_human"]
            else None
        )
    return result


def _chroma_where(filters: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Translate contract filters to a Chroma where-clause. Date-range filters
    are applied as a Python post-filter (Chroma string comparison is limited)."""
    if not filters:
        return None
    clauses = []
    for key in ("doc_type", "document_id", "title"):
        if filters.get(key):
            clauses.append({key: filters[key]})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def _passes_date_filters(meta: Dict[str, Any], filters: Optional[Dict[str, Any]]) -> bool:
    if not filters:
        return True
    ts = meta.get("ingest_ts") or ""
    after, before = filters.get("ingested_after"), filters.get("ingested_before")
    if after and ts < after:
        return False
    if before and ts > before:
        return False
    return True


_SNAPSHOT_ALIASES = frozenset({"investigations", "snapshots", "cases"})
_ALL_ALIASES = frozenset({"all", "*"})
_NO_SNAPSHOTS = "No investigation snapshots are indexed."
_NO_SNAPSHOTS_IN_RANGE = "No investigation snapshots were ingested in the requested date range."


def _collection_alias(collection: Any) -> Optional[str]:
    """Return snapshots, all, or None. None means search that collection name literally."""
    if not isinstance(collection, str):
        return None
    token = collection.strip()
    if token in _SNAPSHOT_ALIASES:
        return "snapshots"
    if token in _ALL_ALIASES:
        return "all"
    return None


def _ready_snapshot_collections(
    rows: list, filters: Optional[Dict[str, Any]] = None
) -> list:
    """Ready investigation snapshots, in registry order, each collection once.

    ingested_after / ingested_before are applied to the registry row's
    ingest_ts here, before any cap, so older matching snapshots are reachable.
    Chunks carry the same ingest_ts, so the chunk post-filter agrees.
    """
    names = []
    seen = set()
    for row in rows:
        if row.get("kind") != "snapshot" or row.get("ingest_status") != "ready":
            continue
        if not _passes_date_filters(row, filters):
            continue
        name = row.get("collection")
        if not name or name in seen:
            continue
        seen.add(name)
        names.append(name)
    return names


def _empty_corpus(
    query: str,
    collection: str,
    filters: Optional[Dict[str, Any]],
    k: int,
    round: Optional[int],
    sub_query_id: Optional[str],
    message: str,
) -> Dict[str, Any]:
    registry.log_retrieval(query, collection, filters, k, [], [], 0, 0, round, sub_query_id)
    return success_response(
        {
            "results": [],
            "corpus_empty": True,
            "collection": collection,
            "latency_ms": 0,
            "message": message,
        }
    )


def _candidate_matches(candidate: Dict[str, Any], filters: Optional[Dict[str, Any]]) -> bool:
    if not _passes_date_filters(candidate["metadata"], filters):
        return False
    if not filters:
        return True
    return all(
        candidate["metadata"].get(key) == filters[key]
        for key in ("doc_type", "document_id", "title")
        if filters.get(key)
    )


def _do_search(
    query: str,
    k: int = 5,
    collection: str = "documents",
    filters: Optional[Dict[str, Any]] = None,
    round: Optional[int] = None,
    sub_query_id: Optional[str] = None,
) -> Dict[str, Any]:
    kind = _collection_alias(collection)
    if kind is None:
        return _search_one(query, k, collection, filters, round, sub_query_id)
    return _search_aliased(query, k, collection, filters, round, sub_query_id, kind)


def _search_one(
    query: str,
    k: int = 5,
    collection: str = "documents",
    filters: Optional[Dict[str, Any]] = None,
    round: Optional[int] = None,
    sub_query_id: Optional[str] = None,
) -> Dict[str, Any]:
    start = time.monotonic()
    try:
        corpus_count = chroma.count(collection)
    except Exception:
        return error_response("STORAGE_UNAVAILABLE", "Cannot read the collection index; corpus contents are unknown.")
    try:
        if corpus_count == 0:
            registry.log_retrieval(query, collection, filters, k, [], [], 0, 0, round, sub_query_id)
            return success_response(
                {
                    "results": [],
                    "corpus_empty": True,
                    "collection": collection,
                    "latency_ms": 0,
                    "message": f"Collection '{collection}' is empty — nothing indexed yet.",
                }
            )
        query_embedding = embedder.embed_query(query)
    except ModelsNotCachedError as exc:
        return error_response("MODELS_NOT_CACHED", str(exc))

    # Hybrid: dense + BM25 legs fused by RRF (FR-021)
    candidates = hybrid_retrieve(
        chroma, bm25, collection, query, query_embedding, where=_chroma_where(filters)
    )
    # Date-range + (BM25-leg) metadata post-filters
    candidates = [
        c
        for c in candidates
        if _passes_date_filters(c["metadata"], filters)
        and (not filters or all(
            c["metadata"].get(key) == filters[key]
            for key in ("doc_type", "document_id", "title")
            if filters.get(key)
        ))
    ]

    # Local cross-encoder rerank -> top-k, low_confidence flagged (FR-022/024)
    top = reranker.rerank(query, candidates, k, config.RELEVANCE_FLOOR)

    results = []
    for c in top:
        hit = {"chunk_id": c["chunk_id"], "text": c["text"], "metadata": c["metadata"], "score": c["score"]}
        results.append(_result_from_hit(hit, c["low_confidence"]))

    latency_ms = int((time.monotonic() - start) * 1000)
    registry.log_retrieval(
        query,
        collection,
        filters,
        k,
        [r["chunk_id"] for r in results],
        [r["score"] for r in results],
        latency_ms,
        sum(1 for r in results if r["low_confidence"]),
        round,
        sub_query_id,
    )
    return success_response(
        {
            "results": results,
            "corpus_empty": False,
            "collection": collection,
            "latency_ms": latency_ms,
        }
    )


_STORAGE_UNAVAILABLE = "Cannot read the collection index; corpus contents are unknown."


def _alias_log_name(collection: str, searched: list) -> str:
    """Retrieval-log collection for an alias: the alias plus what was searched."""
    return f"{collection.strip()} -> {','.join(searched)}"


def _search_aliased(
    query: str,
    k: int,
    collection: str,
    filters: Optional[Dict[str, Any]],
    round: Optional[int],
    sub_query_id: Optional[str],
    kind: str,
) -> Dict[str, Any]:
    """Search the newest ready snapshots, or documents plus those snapshots.

    At most config.INVESTIGATION_MAX_COLLECTIONS snapshot collections are
    searched, newest first (registry order is ingest_ts DESC). A missing or
    unreadable snapshot collection is skipped, but when every snapshot
    collection is unreadable the result is STORAGE_UNAVAILABLE, not an empty
    corpus. The document corpus always fails closed on `all` / `*`.

    The ingested_* date filters select snapshot collections from the registry
    before the cap, so the cap counts only snapshots in the requested range.
    The response reports collections_searched and collections_skipped (left
    out by the cap) as counts.

    Merge order: with the cross-encoder on, by its score; one search then
    reranks up to cap x 2k candidates (500 at the defaults with k=5) on CPU.
    In passthrough the score is the dense cosine, which is 0.0 for BM25-only
    hits, so hits are merged on the fused (RRF) score instead. RRF is
    rank-based and every collection uses the same k=60 and depth, so the
    merge interleaves collections by rank, not by how strong each match is:
    a collection's top hit scores 2/61 when both legs rank it first, whether
    that collection matches the query well or barely at all.
    """
    start = time.monotonic()
    rows = registry.list_documents()
    snapshots = _ready_snapshot_collections(rows, filters)
    cap = config.INVESTIGATION_MAX_COLLECTIONS
    skipped = max(0, len(snapshots) - cap)
    if skipped:
        log.warning(
            "alias %s: searching the newest %d of %d snapshot collections",
            collection, cap, len(snapshots),
        )
        snapshots = snapshots[:cap]
    if kind == "snapshots":
        names = snapshots
        if not names:
            dated = bool(filters) and bool(
                filters.get("ingested_after") or filters.get("ingested_before")
            )
            message = (
                _NO_SNAPSHOTS_IN_RANGE
                if dated and _ready_snapshot_collections(rows)
                else _NO_SNAPSHOTS
            )
            return _empty_corpus(
                query, collection, filters, k, round, sub_query_id, message
            )
    else:
        names = []
        seen = set()
        for name in (config.DOCUMENTS_COLLECTION, *snapshots):
            if name and name not in seen:
                seen.add(name)
                names.append(name)

    def fatal(name: str) -> bool:
        return kind == "all" and name == config.DOCUMENTS_COLLECTION

    readable = []
    unreadable = 0
    for name in names:
        try:
            count = chroma.count(name)
        except Exception:
            if fatal(name):
                return error_response("STORAGE_UNAVAILABLE", _STORAGE_UNAVAILABLE)
            log.warning("skipping unreadable snapshot collection %s", name)
            unreadable += 1
            continue
        if count > 0:
            readable.append(name)

    if kind == "snapshots" and unreadable == len(names):
        return error_response("STORAGE_UNAVAILABLE", _STORAGE_UNAVAILABLE)

    if not readable:
        message = (
            _NO_SNAPSHOTS
            if kind == "snapshots"
            else f"Collection '{collection}' is empty — nothing indexed yet."
        )
        return _empty_corpus(query, collection, filters, k, round, sub_query_id, message)

    try:
        query_embedding = embedder.embed_query(query)
    except ModelsNotCachedError as exc:
        return error_response("MODELS_NOT_CACHED", str(exc))

    # Each collection keeps its own fused order; at most 2k survive per
    # collection so a wide fan-out does not flood the reranker.
    per_collection = max(1, k) * 2
    candidates = []
    searched = []
    for name in readable:
        try:
            hits = hybrid_retrieve(
                chroma, bm25, name, query, query_embedding, where=_chroma_where(filters)
            )
        except Exception:
            if fatal(name):
                return error_response("STORAGE_UNAVAILABLE", _STORAGE_UNAVAILABLE)
            log.warning("skipping unreadable snapshot collection %s", name)
            continue
        searched.append(name)
        kept = 0
        for hit in hits:
            if kept >= per_collection:
                break
            copied = dict(hit)
            copied["metadata"] = dict(copied.get("metadata") or {})
            if not _candidate_matches(copied, filters):
                continue
            copied["_searched_collection"] = name
            candidates.append(copied)
            kept += 1

    if kind == "snapshots" and not searched:
        return error_response("STORAGE_UNAVAILABLE", _STORAGE_UNAVAILABLE)

    if reranker.uses_model():
        scored = reranker.rerank(
            query, candidates, max(k, len(candidates)), config.RELEVANCE_FLOOR
        )
        scored.sort(key=lambda c: (-c["score"], str(c.get("chunk_id"))))
    else:
        # RRF uses the same k and leg depth in every collection, so fused
        # scores interleave collections by rank. Passthrough keeps this order.
        candidates.sort(
            key=lambda c: (
                -float(c.get("rrf_score") or 0.0),
                -float(c.get("dense_score") or 0.0),
                str(c.get("chunk_id")),
            )
        )
        scored = reranker.rerank(query, candidates, k, config.RELEVANCE_FLOOR)
    top = scored[:k]

    results = []
    for c in top:
        hit = {
            "chunk_id": c["chunk_id"],
            "text": c["text"],
            "metadata": c["metadata"],
            "score": c["score"],
        }
        result = _result_from_hit(hit, c["low_confidence"])
        source = c.get("_searched_collection")
        if source and "collection" not in result:
            result["collection"] = source
        results.append(result)

    latency_ms = int((time.monotonic() - start) * 1000)
    registry.log_retrieval(
        query,
        _alias_log_name(collection, searched),
        filters,
        k,
        [r["chunk_id"] for r in results],
        [r["score"] for r in results],
        latency_ms,
        sum(1 for r in results if r["low_confidence"]),
        round,
        sub_query_id,
    )
    return success_response(
        {
            "results": results,
            "corpus_empty": False,
            "collection": collection,
            "latency_ms": latency_ms,
            "collections_searched": len(searched),
            "collections_skipped": skipped,
        }
    )


@_task_tool
def rag_search(
    query: str,
    k: int = 5,
    collection: str = "documents",
    filters: Optional[Dict[str, Any]] = None,
    round: Optional[int] = None,
    sub_query_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Search the knowledge base. Returns top-k chunks with citation metadata.

    collection:
      documents (default), or any other name — that collection only.
      investigations, snapshots, or cases — the newest ready investigation
      snapshots (at most RAG_INVESTIGATION_MAX_COLLECTIONS, default 50, after
      the date filters), merged by rerank score, or by per-collection rank
      when reranking is off. Each hit includes its source collection, and the
      response counts collections_searched and collections_skipped (over the cap).
      all or * — the document corpus plus those snapshots.
    When no investigation snapshots are indexed, the snapshot aliases return an
    empty corpus and say so. A missing or unreadable snapshot collection is
    skipped; if none can be read the result is STORAGE_UNAVAILABLE.

    Filters: doc_type, document_id, title, ingested_after, ingested_before.
    The date filters compare ingest_ts (when content was indexed), also for
    snapshots, not a snapshot's capture_ts. On the aliases they also pick
    which snapshot collections count toward the cap.
    Results below the relevance floor are flagged low_confidence, never dropped."""
    return _do_search(query, k, collection, filters, round, sub_query_id)


# ---------------------------------------------------------------------
# Document management (GP-6, FR-050 – FR-054)
# ---------------------------------------------------------------------
from datetime import datetime, timezone


def _age_human(capture_ts: Optional[str]) -> Optional[str]:
    """'captured 2026-07-16 14:02 UTC — 31 days ago' (FR-027)."""
    if not capture_ts:
        return None
    try:
        captured = datetime.fromisoformat(capture_ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    days = max(0, (datetime.now(timezone.utc) - captured).days)
    age = "today" if days == 0 else ("1 day ago" if days == 1 else f"{days} days ago")
    return f"captured {captured.strftime('%Y-%m-%d %H:%M')} UTC — {age}"


def _snapshot_age_days(capture_ts: Optional[str]) -> Optional[int]:
    if not capture_ts:
        return None
    try:
        captured = datetime.fromisoformat(capture_ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return max(0, (datetime.now(timezone.utc) - captured).days)


def _doc_public(row: Dict[str, Any]) -> Dict[str, Any]:
    out = {
        k: row.get(k)
        for k in (
            "id",
            "kind",
            "title",
            "source",
            "doc_type",
            "version",
            "collection",
            "ingest_ts",
            "page_count",
            "chunk_count",
            "ingest_status",
            "error",
        )
    }
    if row["kind"] == "snapshot":
        days = _snapshot_age_days(row.get("capture_ts"))
        out.update(
            {
                "capture_ts": row.get("capture_ts"),
                "capture_devices": json.loads(row["capture_devices"]) if row.get("capture_devices") else [],
                "capture_commands": json.loads(row["capture_commands"]) if row.get("capture_commands") else [],
                "redaction_counts": json.loads(row["redaction_counts"]) if row.get("redaction_counts") else {},
                "age_human": _age_human(row.get("capture_ts")),
                "stale": days is not None and days > config.SNAPSHOT_WARN_DAYS,
            }
        )
    if row["kind"] == "replica":
        # feature 065 FR-008: a replica must be visibly distinguishable from
        # a locally-authored document everywhere collections are listed.
        out.update(
            {
                "source_peer_identity": row.get("source_peer_identity"),
                "source_collection_id": row.get("source_collection_id"),
                "source_embedding_model": row.get("source_embedding_model"),
                "replicated_at": row.get("replicated_at"),
            }
        )
    return out


def _do_list(kind: str = "all") -> Dict[str, Any]:
    documents, snapshots, replicas = [], [], []
    for row in registry.list_documents():
        if row["kind"] == "document" and kind in ("all", "documents"):
            documents.append(_doc_public(row))
        elif row["kind"] == "snapshot" and kind in ("all", "snapshots"):
            snapshots.append(_doc_public(row))
        elif row["kind"] == "replica" and kind in ("all", "replicas"):
            replicas.append(_doc_public(row))
    return success_response({"documents": documents, "snapshots": snapshots, "replicas": replicas})


@mcp.tool()
def rag_list(kind: str = "all") -> Dict[str, Any]:
    """List indexed documents, snapshots, and replicas (separately) with full
    metadata. Replicas (feature 065) are collections copied in from a
    federated peer's RAG via n2n replication — each carries its source peer
    identity, source collection id, source embedding model, and replication
    timestamp, distinguishing it from a locally-authored document.
    kind: documents|snapshots|replicas|all."""
    return _do_list(kind)


def _dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def _do_stats() -> Dict[str, Any]:
    rows = registry.list_documents()
    ready = [r for r in rows if r["ingest_status"] == "ready"]
    return success_response(
        {
            "document_count": sum(1 for r in ready if r["kind"] == "document"),
            "snapshot_count": sum(1 for r in ready if r["kind"] == "snapshot"),
            "total_chunks": sum(r["chunk_count"] or 0 for r in ready),
            "disk_usage_bytes": _dir_size(config.DATA_DIR),
            "embedding_model": config.EMBEDDING_MODEL,
            "reranker_model": config.RERANKER_MODEL,
            "rerank_enabled": config.RERANK_ENABLED,
            "collections": sorted({r["collection"] for r in ready} | {config.DOCUMENTS_COLLECTION}),
            "schema_version": registry.schema_version(),
            "telemetry": registry.telemetry(),
        }
    )


@mcp.tool()
def rag_stats() -> Dict[str, Any]:
    """Corpus totals (docs, chunks, disk usage, models, collections) plus rolling
    retrieval telemetry (query count, mean latency, re-retrieval and low-confidence rates)."""
    return _do_stats()


def _do_update_metadata(
    document_id: str,
    doc_type: Optional[str] = None,
    title: Optional[str] = None,
    version: Optional[str] = None,
) -> Dict[str, Any]:
    row = registry.get(document_id)
    if not row:
        return error_response("NOT_FOUND", f"No document with id '{document_id}'")
    if doc_type is not None and doc_type not in config.DOC_TYPES:
        return error_response(
            "PARSE_FAILED", f"doc_type must be one of {', '.join(config.DOC_TYPES)}"
        )
    updated = registry.update_metadata(document_id, doc_type=doc_type, title=title, version=version)
    chroma.update_document_metadata(
        row["collection"], document_id, {"doc_type": doc_type, "title": title}
    )
    audit = gait_log("update_metadata", f"{document_id}: doc_type={doc_type} title={title} version={version}")
    return success_response(_doc_public(updated), audit=audit)


@mcp.tool()
def rag_update_metadata(
    document_id: str,
    doc_type: Optional[str] = None,
    title: Optional[str] = None,
    version: Optional[str] = None,
) -> Dict[str, Any]:
    """Edit a document's doc_type (vendor|standard|customer|install-guide|other),
    title, or version. Updates registry and chunk metadata."""
    return _do_update_metadata(document_id, doc_type, title, version)


_CONFIRM_NOTICE = (
    "Confirmation required: this is a destructive corpus operation. Confirm with "
    "the user, then call again with confirmed=true (FR-053 human-in-the-loop gate)."
)


def _do_delete(document_id: str, confirmed: bool = False) -> Dict[str, Any]:
    row = registry.get(document_id)
    if not row:
        return error_response("NOT_FOUND", f"No document with id '{document_id}'")
    if not confirmed:
        return success_response(
            {"deleted": False, "confirmation_required": True, "message": _CONFIRM_NOTICE,
             "title": row["title"], "chunk_count": row["chunk_count"]}
        )
    removed = _remove_document_from_indexes(row)
    if row.get("source_path"):
        shutil.rmtree(Path(row["source_path"]).parent, ignore_errors=True)
    if row["kind"] == "snapshot" and row["collection"].startswith("snapshot_"):
        chroma.delete_collection(row["collection"])
        bm25.delete_collection(row["collection"])
    registry.delete(document_id)
    audit = gait_log("delete", f"deleted '{row['title']}' ({document_id}, {removed} chunks) — user-confirmed")
    return success_response({"deleted": True, "chunks_removed": removed, "title": row["title"]}, audit=audit)


@mcp.tool()
def rag_delete(document_id: str, confirmed: bool = False) -> Dict[str, Any]:
    """Delete a document or snapshot: removes chunks from dense AND keyword
    indexes plus the retained original. Requires confirmed=true after the user
    has explicitly approved (destructive — HIIL gate)."""
    return _do_delete(document_id, confirmed)


def _do_reindex(document_id: str, confirmed: bool = False) -> Dict[str, Any]:
    row = registry.get(document_id)
    if not row:
        return error_response("NOT_FOUND", f"No document with id '{document_id}'")
    if row["kind"] == "snapshot":
        return error_response("NOT_FOUND", "Snapshots have no retained source — they cannot be re-indexed.")
    if not row.get("source_path") or not Path(row["source_path"]).exists():
        return error_response("NOT_FOUND", f"Retained source for '{row['title']}' is missing.")
    if not confirmed:
        return success_response(
            {"reindexed": False, "confirmation_required": True, "message": _CONFIRM_NOTICE,
             "title": row["title"]}
        )
    source_path = row["source_path"]
    doc_type, title, version, source = row["doc_type"], row["title"], row["version"], row["source"]
    result = _do_ingest(source_path, doc_type, title, version, source, _replace_id=document_id)
    if result.get("success"):
        result["audit"] = gait_log("reindex", f"re-indexed '{title}' under current chunking/embedding config — user-confirmed")
    return result


@mcp.tool()
def rag_reindex(document_id: str, confirmed: bool = False) -> Dict[str, Any]:
    """Re-chunk and re-embed a document from its retained original (use after
    chunking/embedding config changes). Requires confirmed=true after the user
    has explicitly approved (HIIL gate)."""
    return _do_reindex(document_id, confirmed)


# ---------------------------------------------------------------------
# Snapshots — opt-in only, secret-scrubbed, staleness-tagged (FR-070 – FR-075)
# ---------------------------------------------------------------------
import hashlib as _hashlib
import re as _re

from ingestion.parsers import Section as _Section
from scrubber import scrub


def _do_snapshot(
    label: str,
    content: str,
    source_description: str,
    devices: Optional[list] = None,
    commands: Optional[list] = None,
    capture_ts: Optional[str] = None,
) -> Dict[str, Any]:
    if not content or not content.strip():
        return error_response("PARSE_FAILED", "Snapshot content is empty.")
    # Same cap as every other ingestion path, checked before scrubbing (F-011).
    max_bytes = int(config.MAX_DOC_MB * 1024 * 1024)
    if len(content) > max_bytes or len(content.encode("utf-8", "surrogatepass")) > max_bytes:
        return error_response(
            "SIZE_LIMIT_EXCEEDED",
            f"Snapshot content exceeds the {config.MAX_DOC_MB} MB document limit (RAG_MAX_DOC_MB).")

    slug = _re.sub(r"[^A-Za-z0-9_-]+", "-", label.strip()).strip("-") or "snapshot"
    ts = capture_ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    collection = f"snapshot_{slug}_{ts.replace(':', '').replace('+', '')}"

    # Secret scrubbing BEFORE vectorization — counts include explicit zeros
    scrubbed, redaction_counts = scrub(content)

    content_hash = _hashlib.sha256(scrubbed.encode()).hexdigest()
    devices, commands = devices or [], commands or []

    snap_id = registry.new_document(
        kind="snapshot",
        title=slug,
        source=source_description,
        doc_type="other",
        content_hash=content_hash,
        collection=collection,
        capture_ts=ts,
        capture_devices=devices,
        capture_commands=commands,
    )
    try:
        registry.set_status(snap_id, "parsing")
        section = _Section(heading_path=[source_description])
        for para in _re.split(r"\n\s*\n", scrubbed):
            para = para.strip()
            if para:
                section.blocks.append(("atomic", para, None))
        parsed = ParsedDocument(
            title=slug, sections=[section], page_count=None, content_hash=content_hash
        )
        chunk_count = _index_parsed_document(
            snap_id,
            parsed,
            collection,
            "other",
            source_description,
            kind="snapshot",
            extra_chunk_meta={
                "capture_ts": ts,
                "device": ", ".join(devices) or None,
                "command": ", ".join(commands) or None,
            },
        )
        registry.finalize(snap_id, chunk_count=chunk_count, redaction_counts=redaction_counts)
    except ModelsNotCachedError as exc:
        registry.set_status(snap_id, "error", error=str(exc))
        return error_response("MODELS_NOT_CACHED", str(exc))
    except IngestError as exc:
        registry.set_status(snap_id, "error", error=exc.message)
        return error_response(exc.code, exc.message)

    total_redactions = sum(redaction_counts.values())
    audit = gait_log(
        "snapshot",
        f"snapshot '{slug}' -> {collection} ({chunk_count} chunks, "
        f"{total_redactions} redactions, devices={devices}, commands={commands}) "
        f"— explicitly user-requested and scope-confirmed",
    )
    return success_response(
        {
            "snapshot_id": snap_id,
            "collection": collection,
            "chunk_count": chunk_count,
            "capture_ts": ts,
            "redaction_counts": redaction_counts,
            "total_redactions": total_redactions,
            "message": (
                f"Snapshot stored in '{collection}'. Redactions: "
                + ", ".join(f"{k}: {v}" for k, v in redaction_counts.items() if v)
                + (" (none found — 0 redactions)" if total_redactions == 0 else "")
            ),
        },
        audit=audit,
    )


@mcp.tool()
def rag_snapshot(
    label: str,
    content: str,
    source_description: str,
    devices: Optional[list] = None,
    commands: Optional[list] = None,
    capture_ts: Optional[str] = None,
) -> Dict[str, Any]:
    """Vectorize explicitly requested live network output into a NEW timestamped
    snapshot collection (never 'documents'). OPT-IN ONLY: never call this
    automatically, from a heartbeat, or as a side effect — the user must
    explicitly request it and confirm scope first. Content is secret-scrubbed
    before vectorization; redaction counts are reported per type."""
    return _do_snapshot(label, content, source_description, devices, commands, capture_ts)


def main() -> None:
    log.info(
        f"rag-mcp ready (embedding={config.EMBEDDING_MODEL}, "
        f"reranker={config.RERANKER_MODEL}, rerank_enabled={config.RERANK_ENABLED})"
    )
    mcp.run()


if __name__ == "__main__":
    main()
