"""Spec 288. Standalone named operator access to a local, reviewed policy store.

No activation or approval through a model tool. The operator's private source
snapshot is read outside the identity lock, between authorization decisions.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import re
import sys
import threading
import uuid

from . import named_reviews, resource_policy
from .local_accounts import digest
from .named_delegation import enabled
from .protected_contract import ProtectedError, encode, exact, require, sha256

TOOL = 'configuration-baseline'
TENANT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,62}')
_LOCK = threading.Lock()


def _library():
    """Load only the installed sibling implementation. No import from the current directory."""
    root = Path(__file__).resolve().parents[3] / 'baseline-mcp' / 'baselines'
    require((root/'__init__.py').is_file(), 'baseline_unavailable', 503)
    name = '_netclaw_baselines'
    with _LOCK:
        if name not in sys.modules:
            spec = importlib.util.spec_from_file_location(name, root/'__init__.py')
            package = importlib.util.module_from_spec(spec)
            sys.modules[name] = package
            spec.loader.exec_module(package)
        require(Path(sys.modules[name].__file__).resolve() == root/'__init__.py', 'baseline_unavailable',503)
        from _netclaw_baselines import sources, workspace
        return sources, workspace


def package_digest():
    import hashlib
    root=Path(__file__).resolve().parents[3]/'baseline-mcp'/'baselines'
    files={}
    for path in sorted(root.glob('*.py')):
        require(path.resolve()==path and not path.stat().st_mode & 0o022,'baseline_package_changed',503)
        files[path.name]=hashlib.sha256(path.read_bytes()).hexdigest()
    require('providers.py' in files,'baseline_unavailable',503)
    return sha256(dict(schema='netclaw.baselines.engine.v1',files=files))


def provider_contract(common):
    _library()
    from _netclaw_baselines.providers import Contract
    return Contract(common)


def _folder(service):
    path = getattr(service.owner,'directory',None)
    return Path(path)/'baselines' if path else None


def _explicit(tx, hashed):
    # Legacy wildcards cannot silently add a tenant or a new operation. Keep ALL denies.
    return [rule for rule in tx.approver_rules(hashed)
            if rule['effect']=='deny' or (TOOL in rule['scope'].get('tool',[])
                and any(name.startswith('baseline:') for name in rule['scope'].get('integration',[])))]


def available(service, cookie):
    folder = _folder(service)
    if not enabled(service,'border') or not folder or not folder.is_dir() or folder.is_symlink():
        return False
    hashed = digest(cookie)
    return service.owner.local._named_tx(hashed,'baseline',{},
        lambda tx: resource_policy.has_possible_allow(_explicit(tx,hashed),'read'))


def read_source(service, tenant, op):
    sources, _ = _library()
    folder = _folder(service)
    data = sources.source(sources.private_json(folder/(tenant+'.json')))
    require(data['tenant']==tenant,'baseline_denied',403)
    git = None
    if op=='import_git' and data.get('git_commit'):
        git = sources.git_definition(folder/(tenant+'-standards'),data['git_commit'])
    return data, git


class NamedAuthority:
    def __init__(self,tx,hashed,tenant,border):
        self.tx,self.hashed,self.tenant,self.border = tx,hashed,tenant,border
        self.actor = tx.subject(hashed)
        self.rules = _explicit(tx,hashed)
        self.revision,self.expires_ms = tx.query_lifetime(hashed)
        self._visible_profiles={}

    def historical(self,stamp):
        if (stamp['actor']!=self.actor or stamp['revision']!=self.revision
                or stamp['expires_ms']<=self.tx.now or not self.allowed('diagnose',[])):
            return False
        key=(stamp['profile'],stamp['digest'])
        if key not in self._visible_profiles:
            try:
                from . import named_reachability as courier
                directory=Path(self.tx.accounts.authority.directory)/'baseline-evidence'
                profile=courier.Engine(directory,key[0],resource=True)
                allowed=(profile.revision==key[1] and profile.doc['subject']==self.actor
                         and profile.doc['tenant']==self.tenant
                         and not (directory/(key[0]+'.clients.json')).exists())
            except Exception:
                allowed=False
            self._visible_profiles[key]=allowed
        return self._visible_profiles[key]

    def scope(self,targets):
        unit = {'border':[self.border],'tool':[TOOL],'integration':['baseline:'+self.tenant]}
        return [dict(unit,device=[device]) for device in targets] if targets else [unit]

    def allowed(self,action,targets):
        scopes = self.scope(targets)
        d = self.tx.decision(self.hashed,action,scopes)
        self.expires_ms=min(self.expires_ms,d['expires_ms'])
        return (d['allowed'] and d['subject']==self.actor and self.revision==d['revision']
                and resource_policy.permits(self.rules,self.actor,[],action,scopes,self.tx.now))

    def stamp(self,action,targets):
        person = self.tx.person(self.hashed)
        require(person,'independent_enrollment_required',403)
        return {'requester':self.actor,'request_session':self.hashed,'request_person':person,
                'request_attestor':list(self.tx.certifier(self.hashed)), 'permission':action}

    def confirmation(self,row):
        origin = row['origin']
        request = dict(origin,plan={'resources':self.scope(row['targets'])})
        named_reviews.reviewer(self.tx,self.hashed,request)
        named_reviews.current_requester(self.tx,request,origin['permission'])
        requester = NamedAuthority(self.tx,origin['request_session'],self.tenant,self.border)
        require(requester.allowed(origin['permission'],row['targets']) and requester.allowed('read',row['targets'])
                and list(self.tx.certifier(requester.hashed))==origin['request_attestor'],
                'requester_changed',403)
        return named_reviews.confirmation(self.tx,{'digest':row['digest'],'revision':self.revision},self.hashed)


def _event(a, op, outcome, result=None, targets=()):
    tx = a.tx
    head = named_reviews.audit_head(tx)
    allowed = outcome!='refused'
    unit = a.scope(targets) if allowed else [{'border':[a.border]}]
    # Link each lifecycle event to the same draft. Only server-created rows
    # supply identities, never an untrusted request or a nested definition.
    lifecycle = allowed and op in ('draft','propose','import_git','propose_discovery','exception',
                                    'review','decide','inspect')
    review_id = str(uuid.UUID(result['id'])) if lifecycle else str(uuid.uuid4())
    requester = result['requester'] if lifecycle else a.actor
    reviewer = a.actor if op=='decide' and allowed else None
    # Only a digest of the response enters the transferable audit record.
    ref = sha256(['netclaw.baseline.v1', tx.audience,op,outcome,result])
    named_reviews.append_payload(tx, {
        'audience':tx.audience,'sequence':head['sequence']+1,'previous':head['hash'],'actor':a.actor,
        'requester':requester,'approver':reviewer,'at_ms':tx.now,
        'event':'baseline_'+(op if allowed else 'refused'),'review_id':review_id,
        'revision':a.revision,'digest':ref,'action':op,'resources':unit,
        'targets':list(targets) if targets and allowed else [a.border],
        'summary':TOOL,'change_ref':None,'state':result['state'] if reviewer else outcome})


def _key(tx, tenant):
    return 'identity/baselines/'+sha256([tx.audience,tenant])


def _versions(tx,workspace,tenant,source):
    bank=tx.get(_key(tx,tenant)) or workspace.empty(tenant)
    org=tx.get(_key(tx,'organization')) if source['inherit'] and tenant!='organization' else None
    return bank,workspace.active(org) if org else []


def _collect(service,cookie,first,source,workspace,op,payload,loop):
    """Plan under the identity lock. Release it before any MCP or federation call."""
    from . import named_reachability as courier, protected_contract as c
    from _netclaw_baselines import providers, schema
    tenant=source['tenant']
    actor=first.actor
    profile=payload.pop('evidence_profile')
    nonce=payload.pop('client_nonce')
    c.uuid_field(nonce)
    require(op in providers.OPERATIONS and loop is not None,'baseline_denied',403)
    required,optional={
        'assess':('targets','notify service'), 'prepare':('targets request answers','resource service'),
        'discover':('targets name','threshold minimum'),
        'propose_discovery':('targets name group report','threshold minimum alternative')
    }[op]
    schema.fields(payload,required,optional)
    if 'service' in payload:
        schema.text(schema.ident(payload['service']))
    if 'notify' in payload:
        require(all(ev in workspace.EVENTS for ev in schema.sequence(payload['notify'],4)),'invalid_notification')
    if op in ('discover','propose_discovery'):
        schema.text(schema.ident(payload['name']))
        schema.integer(payload.get('minimum',2),2,64)
        schema.integer(payload.get('threshold',80),1,100)
        if op=='propose_discovery':
            schema.digest(payload['report'])
            schema.integer(payload['group'],0,63)
            schema.integer(payload.get('alternative',0),0,63)
    if 'request' in payload:
        schema.text(payload['request'],512)
        schema.safe(payload.get('answers',{}))
    access=courier.Access(service,cookie,profile,resource=True)
    require(access.doc['tenant']==tenant and access.actor==actor and access.revision==first.revision
            and op in access.doc['operations'],'baseline_denied',403)

    def plan(tx):
        who=NamedAuthority(tx,first.hashed,tenant,first.border)
        bank,inherited=_versions(tx,workspace,tenant,source)
        runner=workspace.Workspace(source,bank,who,tx.now,inherited=inherited)
        targets=runner.group(payload['targets'],workspace.RIGHTS[op])
        require(who.actor==actor and who.revision==first.revision and who.allowed('read',runner.targets)
                and access.doc['entry'] in runner.targets and tx.now<first.expires_ms,'baseline_denied',403)
        needed=None
        if op=='assess':
            # The current standards, never a client field list, define the demand.
            needed={}
            for target in targets:
                rules=workspace.resolve(runner.versions,target,payload.get('service'))['rules']
                item=needed[target['id']]={}
                for rule in rules:
                    item.setdefault(rule['evidence'],set()).add(rule['fact'])
                    if rule['op']=='name':
                        for b in access.doc['bindings']:
                            if b['resource']==target['id'] and providers.KINDS[b['capability']]=='inventory':
                                item.setdefault('inventory',set()).update(b['fields'])
        elif op=='prepare':
            require(isinstance(payload.get('answers'),dict) and isinstance(payload.get('request'),str)
                    and ('resource' not in payload or payload['resource'] in runner.targets),
                    'invalid_baseline_request')
            if 'resource' in payload:
                targets=[r for r in targets if r['id']==payload['resource']]
            from _netclaw_baselines.service import requirements
            needed=requirements(runner.versions,targets,payload['request'],payload['answers'],payload.get('service'))
        return targets,needed,sha256([runner.versions,bank['exceptions']])

    targets,needed,policy=service.owner.local._named_tx(first.hashed,'baseline',{},plan)
    broker=access.open_broker(loop)
    key=sha256(['baseline',actor,nonce])
    broker.journal.claim(key,key,service.owner.now())
    selected,rows,notes=providers.collect(broker,targets,source['evidence'],op,needed,source['max_age_ms'])
    fresh={r['id']:r for r in selected}
    data=dict(source,resources=[fresh.get(r['id'],r) for r in source['resources']],evidence=rows)
    notes.update(profile=profile,client_nonce=nonce)
    until=min([access.expires]+[row['observed_ms']+broker.age for row in notes['citations']+notes['hints']])
    notes['expires_ms']=until
    access.authorize()
    broker.verify_disclosure()
    return data,dict(notes=notes,broker=broker,access=access,key=key,policy=policy,source=sha256(source))


def handle(service, cookie, request, *, loop=None):
    require(enabled(service,'border') and _folder(service),'protected_route_unavailable',404)
    exact(request,'action tenant operation input')
    tenant, op = request['tenant'], request['operation']
    require(isinstance(tenant,str) and TENANT.fullmatch(tenant) and isinstance(op,str)
            and isinstance(request['input'],dict) and len(encode(request))<=65536,'invalid_baseline_request')
    sources, workspace = _library()
    if op in ('assess_due','inbox'):
        from . import named_baseline_windows
        return named_baseline_windows.handle(service,digest(cookie),tenant,op,request['input'])
    require(op in workspace.RIGHTS, 'unsupported_baseline_operation',403)
    hashed = digest(cookie)
    local = service.owner.local
    border = service.identity['installation_id']
    def authorize(tx):
        who = NamedAuthority(tx,hashed,tenant,border)
        if not who.allowed('read',[]) or not who.allowed(workspace.RIGHTS[op],[]):
            _event(who,op,'refused')
            return ProtectedError('baseline_denied',403)
        return who
    first = local._named_tx(hashed,'baseline',{},authorize)
    failure = None
    try:
        data, git = read_source(service,tenant,op)
    except (OSError,ValueError,TypeError,KeyError,ImportError,RecursionError):
        failure = 'git_sync_failed' if op=='import_git' else 'baseline_source_unavailable'
    payload=dict(request['input'])
    collected=None
    if not failure and ('evidence_profile' in payload or 'client_nonce' in payload):
        try:
            data,collected=_collect(service,cookie,first,data,workspace,op,payload,loop)
        except Exception:
            failure='baseline_collection_refused'
    def after(tx):
        actor = authorize(tx)
        if isinstance(actor,ProtectedError):
            return actor
        try:
            require(enabled(service,'border') and first.actor==actor.actor and first.revision==actor.revision
                    and first.tx.audience==tx.audience and tx.now<first.expires_ms,'baseline_authority_changed',403)
            if failure:
                raise ProtectedError(failure,503)
            key = _key(tx,tenant)
            bank,inherited=_versions(tx,workspace,tenant,data)
            runner = workspace.Workspace(data,bank,actor,tx.now,git=git,inherited=inherited)
            if collected:
                access=collected['access']
                actor.collection_stamp=dict(profile=access.doc['id'],digest=access.engine.revision,
                                            actor=actor.actor,revision=actor.revision,expires_ms=access.expires)
                require(access.engine.current() and tx.now<collected['notes']['expires_ms']
                        and sha256(read_source(service,tenant,op)[0])==collected['source']
                        and sha256([runner.versions,bank['exceptions']])==collected['policy'],
                        'baseline_authority_changed',403)
            result = runner.run(op,payload)
            if collected:
                result['collection']=collected['notes']
                require(len(encode(result))<=min(262144,4*collected['broker'].budget.max_result_tokens)
                        and service.owner.now()<collected['notes']['expires_ms'],'baseline_result_limit',413)
            require(actor.allowed('read',runner.targets) and actor.allowed(workspace.RIGHTS[op],runner.targets)
                    and service.owner.now()<actor.expires_ms,'baseline_authority_changed',403)
            encode(result)
            if op in workspace.MUTATIONS:
                encode(bank)
        except (ValueError,KeyError,TypeError,IndexError,RecursionError,OverflowError) as exc:
            _event(actor,op,'refused')
            if isinstance(exc,ProtectedError):
                return exc
            if isinstance(exc,sources.Error):
                return ProtectedError(exc.code,403 if exc.code=='baseline_denied' else 400)
            return ProtectedError('invalid_baseline_request',400)
        if op in workspace.MUTATIONS:
            tx.put(key,bank)
        _event(actor,op,'recorded' if op in workspace.MUTATIONS else 'read',result,runner.targets)
        return result
    result=local._named_tx(hashed,'baseline',{},after)
    if collected:
        try:
            collected['access'].authorize()
            collected['broker'].verify_disclosure()
            collected['broker'].journal.finish(collected['key'],result,service.owner.now())
        except Exception:
            raise ProtectedError('baseline_collection_withheld',403) from None
    return result


def description_gate(tx, hashed, tenant, plan):
    """Recompute a standalone catalog check in the current identity transaction.

    The only file read is the owner's bounded local snapshot. No external
    provider, checkout, remote dispatch or member write occurs in this check.
    """
    import os
    from .named_change_adapter import TOOL as RESTCONF, TEMPLATE
    require(os.environ.get('NETCLAW_R17_NAMED_EXECUTION')=='1' and hasattr(tx,'accounts')
            and isinstance(tenant,str) and TENANT.fullmatch(tenant) and tenant!='organization'
            and plan['tool']==RESTCONF and plan['command_template']==TEMPLATE, 'baseline_unavailable',403)
    intent=plan['description_change']
    device=intent['device']
    who=NamedAuthority(tx,hashed,tenant,tx.audience[0])
    require(all(who.allowed(action,scope) for action in ('read','prepare') for scope in ([],[device])),
            'baseline_denied',403)
    try:
        sources, workspace = _library()
        from _netclaw_baselines.assessment import assess
        from _netclaw_baselines.evidence import Evidence
        data=sources.source(sources.private_json(Path(tx.accounts.authority.directory)/'baselines'/(tenant+'.json')))
        target=next((r for r in data['resources'] if r['id']==device),None)
        attrs=target.get('attributes',{}) if target else {}
        require(data['tenant']==tenant and target and attrs.get('interface')==intent['interface']
                and attrs.get('inventory_role') and [attrs['inventory_role']]==plan['resources'][0].get('device_role'),
                'baseline_scope_changed',409)
        bank=tx.get(_key(tx,tenant))
        require(bank and bank['tenant']==tenant,'baseline_missing',409)
        versions=workspace.active(bank)
        if data['inherit']:
            org=tx.get(_key(tx,'organization'))
            require(org and org['tenant']=='organization','baseline_missing',409)
            versions=workspace.active(org)+versions
        age=data['max_age_ms']
        current=Evidence(target,data['evidence'],tx.now,age).read('configuration','interface.description')
        require(current['state']=='known' and current['value']==intent['before'],'baseline_observation_changed',409)
        report=assess(versions,target,data['evidence'],tx.now,service='interface-description',max_age_ms=age,
                      proposed={'interface.description':intent['after']},exceptions=bank['exceptions'])
        require(report['satisfied'] and any(f['mode']=='mandatory' and f['simulated'] for f in report['findings']),
                'baseline_validation_failed',409)
        # Assessment time varies. Exact scope, evidence timestamps, approved
        # obligations, exceptions and intended values remain part of the review.
        report.pop('assessed_ms')
        return sha256(['netclaw.named-baseline.description.v1',tx.audience,target,current,age,report])
    except ProtectedError:
        raise
    except (OSError,ValueError,TypeError,KeyError,ImportError,IndexError,RecursionError,OverflowError):
        raise ProtectedError('baseline_unavailable',409) from None


def annotate_reachability(access,tx,result,data):
    """Optional local join inside the final disclosure transaction. No client-supplied rules."""
    tenant=access.doc['tenant']
    device=access.doc['entry']
    if not TENANT.fullmatch(tenant) or not data['result'].get('remediation'):
        return
    actor=NamedAuthority(tx,access.hashed,tenant,access.border)
    if (actor.actor!=access.actor or actor.revision!=access.revision
            or not all(actor.allowed(action,scope) for action in ('read','diagnose','prepare')
                       for scope in ([],[device]))):
        return
    try:
        _,workspace=_library()
        from _netclaw_baselines.assessment import review_advice
        source,_=read_source(access.service,tenant,'resolve')
        bank,inherited=_versions(tx,workspace,tenant,source)
        runner=workspace.Workspace(source,bank,actor,tx.now,inherited=inherited)
        target=runner.roster[device]
        require(target['platform']==access.doc['resources'][device]['platform'],'baseline_denied')
        rows,until=review_advice(result,runner.versions,target,runner.rows,tx.now,
                                 exceptions=bank['exceptions'],max_age_ms=runner.age)
        expires=min([data['expires_ms'],actor.expires_ms,*until])
        augmented=dict(data['result'],standards=rows)
        # Missing/oversized reviews must not leak facts or invalidate a scoped operational result.
        if (not rows or access.engine.adaptive.estimate_tokens(augmented)>result.budget.max_result_tokens
                or len(encode(dict(data,result=augmented)))>131072 or access.service.owner.now()>=expires):
            return
    except (OSError,ValueError,TypeError,KeyError,ImportError,RecursionError):
        return
    _event(actor,'resolve','read',rows,[device])
    data.update(result=augmented,expires_ms=expires)
