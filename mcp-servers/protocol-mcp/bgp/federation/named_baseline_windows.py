"""Existing schedulers may request a single authorized window. No timer or external delivery."""
from __future__ import annotations

from contextlib import closing
import os
import sqlite3
import time

from . import named_baseline as named
from .protected_contract import ProtectedError, encode, exact, require, sha256, uuid_field
from .protected_owner import private_database


def _journal(folder):
    path=folder/'window-journal.db'
    try:
        os.close(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600))
    except FileExistsError:
        pass
    return private_database(path,timeout=2)


def _config(folder,tenant,window,now):
    sources,_=named._library()
    from _netclaw_baselines import history, schema
    doc=sources.private_json(folder/(tenant+'.'+window+'.window.json'))
    schema.fields(doc,'schema runner recipients plan expires_ms max_age_ms max_rules runtime_ms retention_ms severity',
                  'service')
    schema.integer(doc['schema'],1,1)
    uuid_field(doc['runner'])
    recipients=schema.sequence(doc['recipients'],32)
    for actor in recipients:
        uuid_field(actor)
    schema.require(len(set(recipients))==len(recipients))
    if 'service' in doc:
        schema.text(schema.ident(doc['service']))
    schema.integer(doc['runtime_ms'],1,60000)
    schema.integer(doc['max_rules'],1,1024)
    schema.integer(doc['max_age_ms'],1,86400000)
    schema.integer(doc['retention_ms'],1,90*86400000)
    schema.integer(doc['expires_ms'],now+1)
    for priority in schema.sequence(doc['severity'],5):
        schema.require(priority in ('critical','high','medium','low','info'))
    plan=doc['plan']
    history.due(plan,now)
    schema.require(plan['tenant']==tenant and plan['id']==window)
    return doc


def _notifications(doc,now,previous,after):
    from _netclaw_baselines.history import compare_reports
    plan=doc['plan']
    events=[]
    if not doc['recipients']:
        return events
    for row in after:
        prior=previous.get(row['resource'])
        if not prior:
            prior=dict(row,findings=[])
        lookup={(r['policy_tenant'],r['baseline'],r['rule']):r['severity']
                for r in prior['findings']+row['findings']}
        for ev in compare_reports(prior,row,plan['notify'])['events']:
            severity=lookup[ev['policy_tenant'],ev['baseline'],ev['rule']]
            if severity in doc['severity']:
                events.append(dict(ev,severity=severity,at_ms=now,service=row.get('service')))
    return events


def handle(service,hashed,tenant,operation,payload):
    """Pin the plan, subject and policy revision across claim, assessment and publication."""
    exact(payload,'window')
    name=payload['window']
    require(isinstance(name,str) and named.TENANT.fullmatch(name),'baseline_denied',403)
    folder=named._folder(service)
    border=service.identity['installation_id']
    inbox=operation=='inbox'
    started=time.monotonic_ns()

    def transaction(callback):
        return service.owner.local._named_tx(hashed,'baseline',{},callback)

    def permitted(tx):
        actor=named.NamedAuthority(tx,hashed,tenant,border)
        require(actor.allowed('read',[]) and (inbox or actor.allowed('diagnose',[])),'baseline_denied',403)
        return actor

    try:
        first=transaction(permitted)
        doc=_config(folder,tenant,name,service.owner.now())
        plan=doc['plan']
        pin=sha256(doc)
        targets=plan['targets']
        _,workspace=named._library()
        from _netclaw_baselines import history

        def check(tx):
            actor=permitted(tx)
            require(actor.actor==first.actor and actor.revision==first.revision and tx.audience==first.tx.audience
                    and actor.allowed('read',targets) and tx.now<first.expires_ms
                    and (actor.actor in doc['recipients'] if inbox else
                         actor.actor==doc['runner'] and actor.allowed('diagnose',targets))
                    and sha256(_config(folder,tenant,name,tx.now))==pin,'baseline_denied',403)
            return actor

        def preflight(tx):
            actor=check(tx)
            source,_=named.read_source(service,tenant,'assess')
            bank,inherited=named._versions(tx,workspace,tenant,source)
            runner=workspace.Workspace(source,bank,actor,tx.now,inherited=inherited)
            runner.group(targets,'read')
            if not inbox:
                total=sum(len(workspace.resolve(runner.versions,runner.roster[k],doc.get('service'))['rules'])
                          for k in targets)
                require(total<=doc['max_rules'],'assessment_limit',403)
            return actor,source,bank,runner

        def current(account,resources):
            return account==tenant and targets==resources and bool(transaction(check))

        def evaluate(tx):
            actor,source,bank,runner=preflight(tx)
            key='identity/baseline-windows/'+sha256([tx.audience,tenant,name])
            stored=tx.get(key) or {}
            # Never release old events to a newly added recipient or a different plan.
            state=stored if stored.get('pin')==pin else {'pin':pin,'notifications':[],'previous':{}}
            visible=[row for row in state['notifications'] if 0<=tx.now-row['at_ms']<doc['retention_ms']]
            if inbox:
                result=dict(window=name,notifications=visible,expires_ms=min(
                    [first.expires_ms,actor.expires_ms,doc['expires_ms']]+
                    [item['at_ms']+doc['retention_ms'] for item in visible]))
            else:
                runner.age=min(runner.age,doc['max_age_ms'])
                options={'service':doc['service']} if 'service' in doc else {}
                result=runner.run('assess',dict(options,targets=targets,notify=plan['notify']))
                events=_notifications(doc,tx.now,state['previous'],result['reports'])
                state.update(previous={r['resource']:r for r in result['reports']},notifications=visible+events)
                require(len(encode(state))<=800000 and len(encode(state['notifications']))<=240000,
                        'workspace_capacity',409)
                result.update(window=name,notifications=len(events),state='assessed')
            require(len(encode(result))<=262144 and
                    (time.monotonic_ns()-started)<=doc['runtime_ms']*1000000
                    and sha256(named.read_source(service,tenant,'assess')[0])==sha256(source)
                    and sha256(_config(folder,tenant,name,service.owner.now()))==pin
                    and service.owner.now()<min(first.expires_ms,actor.expires_ms),'baseline_denied',403)
            if not inbox:
                tx.put(named._key(tx,tenant),bank)
                tx.put(key,state)
            named._event(actor,operation,'read' if inbox else 'recorded',result,targets)
            return result

        if inbox:
            return transaction(evaluate)
        transaction(preflight)
        with closing(_journal(folder)) as db:
            outcome=history.run_due(db,plan,current,lambda _:transaction(evaluate),service.owner.now())
        return outcome if outcome is not None else dict(state='no_due_window',window=name)
    except (OSError,ValueError,TypeError,KeyError,ImportError,RecursionError,sqlite3.Error):
        def refuse(tx):
            actor=named.NamedAuthority(tx,hashed,tenant,border)
            named._event(actor,operation,'refused')
        transaction(refuse)
        raise ProtectedError('baseline_window_refused',403) from None
