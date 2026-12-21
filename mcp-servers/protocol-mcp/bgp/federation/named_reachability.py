"""Opt-in named reachability at the protected operator boundary. Credentials stay at members."""
from __future__ import annotations

import asyncio
import importlib
import importlib.util
from pathlib import Path
import sys
import threading
import uuid

from . import named_evidence as wire, named_reviews, protected_contract as c, resource_policy
from .local_accounts import digest
from .named_delegation import enabled
from .protected_owner import private_file, private_directory

TOOL='reachability_analyze'
ROOT=Path(__file__).resolve().parents[3]/'reachability-mcp'/'reachability'
_LOCK=threading.Lock()


class Engine:
    """Use the installed sibling, with the same whole-package pin as contract v3."""
    def __init__(self,folder,name,*,resource=False):
        from .protected_docker import reachability_engine_files
        c.require(wire.ID.fullmatch(name),'profile_denied',403)
        self.folder=private_directory(folder)
        self.path=self.folder/(name+'.json')
        c.require(self.folder.resolve()==self.folder and self.path.lstat().st_nlink==1,'profile_denied',403)
        raw=c.decode(private_file(self.path,4194304),4194304)
        self.revision=c.sha256(raw)
        pin=raw['engine_sha256']
        c.digest_field(pin)
        self.config={'analysis_reachability':dict(path=str(ROOT),sha256=pin)}
        reachability_engine_files(self.config)
        module='_netclaw_reachability_'+pin
        with _LOCK:
            if module not in sys.modules:
                spec=importlib.util.spec_from_file_location(module,ROOT/'__init__.py')
                lib=importlib.util.module_from_spec(spec)
                sys.modules[module]=lib
                try:
                    spec.loader.exec_module(lib)
                except BaseException:
                    sys.modules.pop(module,None)
                    raise
            c.require(Path(sys.modules[module].__file__)==ROOT/'__init__.py','engine_changed',503)
            self.adaptive=importlib.import_module(module+'.adaptive')
            self.runtime=importlib.import_module(module+'.evidence_runtime')
            self.contract=importlib.import_module(module+'.evidence_contract')
            self.broker=importlib.import_module(module+'.evidence_broker')
        self.extra_pin=None
        if resource:
            from . import named_baseline
            self.extra_pin=named_baseline.package_digest
            c.require(raw.get('baseline_sha256')==self.extra_pin(),'baseline_package_changed',503)
            self.contract=named_baseline.provider_contract(self.contract)
        self.doc=self.contract.profile(raw)
        c.require(self.doc['id']==name and all(b.get('member') or b['adapter']=='archive'
                  for b in self.doc['bindings']),'profile_denied',403)
        # A private archive can contain stale observations. It cannot carry arbitrary
        # records, provider settings, credentials or a second tenant into the Border.
        bindings={(b['resource'],b['capability']):b for b in self.doc['bindings']}
        for item in self.doc['archive']:
            q=self.contract.check_demand(self.doc,item['query'])
            self.contract.observation(item,bindings[(q['resource'],q['capability'])],q,
                                      item['observed_ms'],self.doc['limits']['age_ms'])
        self.source=reachability_engine_files
        c.require(self.current(),'profile_denied',403)

    def current(self,*,verify_code=True):
        if verify_code:
            self.source(self.config)
            if self.extra_pin and self.extra_pin()!=self.doc['baseline_sha256']:
                return False
        return (self.path.lstat().st_nlink==1 and
                c.sha256(c.decode(private_file(self.path,4194304),4194304))==self.revision)


def scope(border,doc,binding=None):
    """Keep tenant, installation, exact integration, device, member and VRF as typed effects."""
    b=binding or {}
    resource='operations' in doc
    action='configuration-baseline' if resource else TOOL
    integration=('baseline:' if resource else 'reachability:')+doc['tenant']
    unit={'border':[border], 'tool':[b.get('tool',action)],'workflow':[doc['id']],
          'integration':[integration], 'device':[b.get('resource',doc['entry'])],
          'tag':['vrf:'+doc['vrf']]}
    if binding:
        unit['mcp']=[b['integration']]
        if 'member' in b:
            unit['member']=[b['member']]
    return unit


def explicit(rules,actor,action,effect,now,*,machine=False):
    """No historical broad grant enables the new action. Never drop a deny."""
    def covers(rule):
        return all(values[0] in rule['scope'].get(key,()) for key,values in effect.items())
    if machine:
        resource_policy.validate_bindings(rules)
        if any(set(r['subject'])!={'account'} for r in rules):
            return False
    selected=[r for r in rules if r['effect']=='deny' or covers(r)]
    return resource_policy.permits(selected,actor,[],action,[effect],now)


def _root(service):
    return Path(service.owner.directory)/'reachability'


def available(service,cookie):
    if not enabled(service,'border') or not getattr(service.owner,'directory',None):
        return False
    folder=_root(service)
    if not folder.is_dir() or folder.is_symlink():
        return False
    hashed=digest(cookie)
    def possible(tx):
        eligible=[r for r in tx.approver_rules(hashed) if r['effect']=='deny' or
                  (TOOL in r['scope'].get('tool',[]) and any(key.startswith('reachability:')
                   for key in r['scope'].get('integration',[])))]
        return resource_policy.has_possible_allow(eligible,'diagnose')
    return service.owner.local._named_tx(hashed,'reachability',{},possible)


class Access:
    def __init__(self,service,cookie,profile,*,resource=False):
        self.service=service
        self.hashed=digest(cookie)
        self.local=service.owner.local
        self.border=service.identity['installation_id']
        path=Path(service.owner.directory)/'baseline-evidence' if resource else _root(service)
        self.engine=Engine(path,profile,resource=resource)
        self.doc=self.engine.doc
        self.revision_hash=self.engine.revision
        self.actor=self.doc['subject']
        c.uuid_field(self.actor)
        self.effect=scope(self.border,self.doc)
        self.revision=None
        self.expires=self.doc['expires_ms']
        self.audience=None
        self.authorize()

    def _event(self,tx,phase,tag):
        head=named_reviews.audit_head(tx)
        named_reviews.append_payload(tx,dict(audience=tx.audience,sequence=head['sequence']+1,previous=head['hash'],
            actor=self.actor,requester=self.actor,approver=None,at_ms=tx.now,event='reachability_'+phase,
            review_id=self.operation,revision=self.revision,digest=tag,action='diagnose',resources=[self.effect],
            targets=[self.doc['entry']],summary=TOOL,change_ref=None,state=phase))

    def authorize(self,binding=None,*,event=None,response=None):
        c.require(enabled(self.service,'border') and self.engine.current(verify_code=binding is None)
                  and not (self.engine.folder/(self.doc['id']+'.clients.json')).exists(),'profile_denied',403)
        def check(tx):
            rules=tx.approver_rules(self.hashed)
            revision,expires=tx.query_lifetime(self.hashed)
            if self.revision is None:
                self.revision,self.audience=revision,tx.audience
            self.expires=min(self.expires,expires)
            c.require(tx.audience==self.audience and revision==self.revision and tx.now<self.expires,
                      'reachability_denied',403)
            effects=[('diagnose',self.effect)]
            if binding:
                effects.append(('read',scope(self.border,self.doc,binding)))
            for action,effect in effects:
                decision=tx.decision(self.hashed,action,[effect])
                self.expires=min(self.expires,decision['expires_ms'])
                c.require(decision['allowed'] and decision['subject']==self.actor and decision['revision']==self.revision
                          and explicit(rules,self.actor,action,effect,tx.now),'reachability_denied',403)
            if response is not None:
                result,data=response
                from . import named_baseline
                named_baseline.annotate_reachability(self,tx,result,data)
                data['expires_ms']=min(data['expires_ms'],self.expires)
                c.require(self.service.owner.now()<data['expires_ms'],'reachability_denied',403)
                self._event(tx,'completed',c.sha256([event[1],data]))
            elif event:
                self._event(tx,*event)
            return True
        return self.local._named_tx(self.hashed,'reachability',{},check)

    def open_broker(self,loop):
        engine=self.engine
        ledger=engine.broker.Journal(engine.folder/'evidence-journal.db')
        def invoke(b,q,seconds):
            c.require(b.get('member') and engine.current() and self.allowed(self.actor,b,q),
                      'member_read_refused',403)
            return wire.wait(loop,wire.send(self.service,self,b,q,seconds),seconds)
        broker=engine.broker.Broker(self.doc,self.actor,authorize=self.allowed,invoke=invoke,
                                    clock=self.service.owner.now,journal=ledger,contract=engine.contract)
        broker.budget.max_seconds=min(broker.budget.max_seconds,120)
        broker.budget.max_result_tokens=min(broker.budget.max_result_tokens,24000)
        return broker

    def allowed(self,actor,b,q):
        return (actor==self.actor and q['tenant']==self.doc['tenant'] and q['vrf']==self.doc['vrf']
                and q['resource']==b['resource'] and q['capability']==b['capability'] and self.authorize(b))


def _run(service,cookie,request,loop):
    access=Access(service,cookie,request['profile'])
    engine=access.engine
    broker=access.open_broker(loop)
    ledger=broker.journal
    nonce=c.sha256(['reachability',access.actor,request['client_nonce']])
    access.operation=str(uuid.uuid4())
    tag=c.sha256([access.revision_hash,request])
    analysis=engine.adaptive
    analysis.selected_request(access.doc,request['flow'])
    if request['reference'] is not None:
        analysis.selected_request(access.doc,request['reference'])
    ledger.claim(nonce,nonce,service.owner.now())
    access.authorize(event=('started',tag))
    try:
        result=analysis.investigate(broker,request['flow'],reference=request['reference'],compare=request['compare'])
        out=analysis.project(result)
        if 'budget' in out:
            out['budget']['elapsed_ms']=round(1000*out['budget'].pop('seconds'))
        expires=min([access.expires]+[e.observed_at_ms+broker.age for e in result.evidence])
        data=dict(schema=1,profile=request['profile'],client_nonce=request['client_nonce'],
                  expires_ms=expires,result=out)
        c.require(len(c.encode(data))<=131072,'result_budget_exceeded',413)
        broker.verify_disclosure()
        access.authorize(event=('completed',tag),response=(result,data))
        ledger.finish(nonce,data,service.owner.now())
        return data
    except Exception:
        access.authorize(event=('withheld',tag))
        raise


async def handle(service,cookie,request):
    c.require(enabled(service,'border'),'method_refused',404)
    c.exact(request,'action profile flow compare reference client_nonce')
    c.uuid_field(request['client_nonce'])
    c.require(isinstance(request['profile'],str) and wire.ID.fullmatch(request['profile'])
              and isinstance(request['flow'],dict) and type(request['compare']) is bool
              and (request['reference'] is None or isinstance(request['reference'],dict))
              and len(c.encode(request))<=4096,'invalid_reachability_request')
    try:
        return await asyncio.to_thread(_run,service,cookie,request,asyncio.get_running_loop())
    except Exception:
        # A path, credential, grant or foreign profile must never become an oracle.
        raise c.ProtectedError('reachability_denied',403) from None
