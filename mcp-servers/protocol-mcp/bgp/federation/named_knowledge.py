"""Protected Border search of explicitly published titles in its installation-owned RAG registry."""
import os
from pathlib import Path
import re
import sqlite3
import stat
import uuid

from . import named_reviews as audit
from .knowledge import _topic_only_default
from .local_accounts import digest
from .protected_contract import ProtectedError, exact, require, sha256, uuid_field

TOOL = 'knowledge-metadata-search'
COLLECTION = re.compile(r'knowledge:([A-Za-z0-9][A-Za-z0-9_.-]{0,79})')


def enabled(service):
    return (service.role == 'border' and not service.open_lab and service.owner is not None and
            getattr(service, 'named_launch_opt_in', False) and os.getenv('NETCLAW_R17_NAMED_EXECUTION') == '1')


def readonly(path):
    # The fixed private installation paths cannot be redirected to another
    # user's database. A missing database must never be silently created.
    require(path.is_absolute() and path == path.resolve(), 'knowledge_unavailable', 503)
    for directory in [path.parent.parent, path.parent]:
        info = directory.stat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not (info.st_mode & 0o022),
                'knowledge_unavailable',503)
    info = path.stat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not (info.st_mode & 0o022),
            'knowledge_unavailable',503)
    db = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, isolation_level=None, timeout=1)
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA trusted_schema=OFF')
    return db


def search_rows(home, name, query, limit):
    from contextlib import closing
    if _topic_only_default():
        raise ProtectedError('knowledge_not_found',404)
    with closing(readonly(home/'n2n/federation.db')) as visibility:
        # The regular federated inventory defaults to visible when a row is
        # absent. Named human retrieval requires an explicit publication.
        require(visibility.execute("SELECT 1 FROM visibility_setting WHERE item_type='knowledge' "
                  "AND item_name=? AND visibility='all_federated'",(name,)).fetchone(), 'knowledge_not_found',404)
        with closing(readonly(home/'rag/rag.db')) as registry:
            # Do not allow a replacement SQL view to redirect a read.
            require(registry.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='documents'").fetchone(),
                    'knowledge_unavailable',503)
            remaining = 250
            def deadline():
                nonlocal remaining
                remaining -= 1
                return int(remaining < 0)
            registry.set_progress_handler(deadline, 1000)
            rows = registry.execute("SELECT id,title,doc_type,page_count FROM documents WHERE collection=? "
                  "AND kind='document' AND ingest_status='ready' AND length(title) BETWEEN 1 AND 256 "
                  "AND length(doc_type) BETWEEN 1 AND 40 AND instr(lower(title),lower(?))>0 ORDER BY title,id LIMIT ?",
                  (name,query,limit))
            docs = []
            for ident,title,kind,pages in rows:
                require(isinstance(ident,str) and re.fullmatch(r'doc_[0-9a-f]{12}',ident), 'invalid_knowledge_metadata',503)
                require(title.isprintable() and kind.isprintable() and
                        (pages is None or type(pages) is int and 0 <= pages <= 1_000_000), 'invalid_knowledge_metadata',503)
                docs.append({'id':ident,'title':title,'doc_type':kind,'page_count':pages})
        require(visibility.execute("SELECT 1 FROM visibility_setting WHERE item_type='knowledge' "
                  "AND item_name=? AND visibility='all_federated'",(name,)).fetchone(), 'knowledge_not_found',404)
        return docs


def knowledge_event(tx, subject, op, resources, outcome, revision):
    head = audit.audit_head(tx)
    target = resources[0].get('integration',resources[0]['border'])[0]
    evidence = sha256(['netclaw.knowledge.read.v1', tx.audience, op, target, outcome, revision])
    audit.append_payload(tx, {'audience':tx.audience,'sequence':head['sequence']+1,'previous':head['hash'],
             'actor':subject,'requester':subject,'approver':None,'at_ms':tx.now,'event':'knowledge_'+outcome,
             'review_id':op,'revision':revision,'digest':evidence,'action':'read','resources':resources,
             'targets':[target],'summary':TOOL,'change_ref':None,'state':outcome})


def search(service, cookie, request):
    require(enabled(service),'method_refused',404)
    exact(request,'action collection query limit')
    require(request['action']=='knowledge_search' and isinstance(request['collection'],str) and
            COLLECTION.fullmatch(request['collection']) and isinstance(request['query'],str) and
            request['query'].isprintable() and 1 <= len(request['query'].strip()) <= 160 and
            len(request['query']) <= 160 and type(request['limit']) is int and 1 <= request['limit'] <= 20,
            'invalid_knowledge_request')
    hashed, op = digest(cookie), str(uuid.uuid4())
    border = service.identity['installation_id']
    uuid_field(border)
    scope = [{'border':[border], 'integration':[request['collection']], 'tool':[TOOL]}]
    home = Path(service.bridge.state_dir).parent
    require(Path(service.bridge.state_dir) == home/'netclaw-federation', 'knowledge_unavailable',503)
    manager = getattr(service, 'manager', None)
    if manager is not None:
        require(Path(manager.base_dir) == home/'n2n', 'knowledge_unavailable',503)
    rag_dir = os.environ.get('RAG_DATA_DIR')
    require(not rag_dir or Path(rag_dir).expanduser() == home/'rag', 'knowledge_unavailable',503)
    local = service.owner.local
    def before(tx):
        decision = tx.decision(hashed,'read',scope)
        if not decision['allowed']:
            # A caller-chosen string is not a verified publication.
            knowledge_event(tx,decision['subject'],op,[{'border':[border]}],'refused',decision['revision'])
            return ProtectedError('knowledge_not_found',404)
        return decision
    first = local._named_tx(hashed,'knowledge',{},before)
    name = COLLECTION.fullmatch(request['collection']).group(1)
    try:
        docs = search_rows(home, name, request['query'].strip(), request['limit'])
    except (sqlite3.Error, OSError, ProtectedError) as exc:
        def refused(tx):
            knowledge_event(tx, first['subject'], op, [{'border':[border]}], 'refused', first['revision'])
        local._named_tx(None,'knowledge',{},refused)
        if isinstance(exc,ProtectedError):
            raise
        raise ProtectedError('knowledge_unavailable',503) from None
    def after(tx):
        try:
            current = tx.decision(hashed,'read',scope)
        except ProtectedError as exc:
            knowledge_event(tx,first['subject'],op,scope,'refused',first['revision'])
            return exc
        ok = current['allowed'] and current['subject'] == first['subject'] and current['revision'] == first['revision']
        knowledge_event(tx,first['subject'],op,scope,'read' if ok else 'refused',current['revision'])
        return {'collection': request['collection'], 'documents': docs} if ok else ProtectedError('knowledge_not_found',404)
    return local._named_tx(hashed,'knowledge',{},after)
