"""Named lifecycle. The host supplies a private transaction, evidence and a live authority."""
from __future__ import annotations

from copy import deepcopy
import hmac
import uuid

from .assessment import assess_group, remediation
from .discovery import discover
from .history import compare_reports, EVENTS
from .evidence import Evidence
from .policy import candidate, model_candidate, resolve, revision
from .schema import (Error, decode, digest, encode, fields, fingerprint, ident, integer,
                     require, resource_id, sequence, text)
from .service import prepare

READS = ('catalog','inspect','export','diff','resolve','history','review')
AUTHOR = ('draft','propose','import_git','discover','propose_discovery')
MUTATIONS = ('draft','propose','import_git','propose_discovery','exception','decide','activate','assess')
RIGHTS = {**{k:'read' for k in READS}, **{k:'administer' for k in AUTHOR},
          'assess':'diagnose','prepare':'prepare','exception':'prepare',
          'activate':'administer','decide':'approve','review':'approve'}


def empty(tenant):
    return {'tenant':ident(tenant),'drafts':{},'versions':{},'active':{},'exceptions':[], 'history':{}}


def _visible(draft):
    return dict({k:v for k,v in draft.items() if k!='origin'},requester=draft['origin']['requester'])


def _targets(data):
    return sorted({scope['resource'] for scope in [data['scope'],*(r.get('scope',{}) for r in data['rules'])]
                   if 'resource' in scope})


def active(bank):
    return [bank['versions'][v] for _,v in sorted(bank['active'].items())]


def definitions(bank, inherited):
    return [*inherited, *active(bank)]


def _differences(old, new):
    changes = []
    for key in sorted(old.keys() | new.keys()):
        if encode(old.get(key)) != encode(new.get(key)):
            changes.append({'field':key,'before':old.get(key),'after':new.get(key)})
    return changes


class Workspace:
    """One request. Stage writes, commit only a complete, bounded, successful response."""

    def __init__(self, source, bank, authority, now, *, git=None, inherited=()):
        require(source['tenant']==bank['tenant'], 'tenant_denied')
        self.tenant, self.source = bank['tenant'], source
        self.auth, self.now, self.git = authority, integer(now,1), git
        self.stored, self.bank = bank, deepcopy(bank)
        self.roster = {r['id']:r for r in source['resources']}
        self.age = source['max_age_ms']
        self.rows = source['evidence']
        self.limit = source['resource_limit']
        self.targets = []
        self.versions = definitions(bank,inherited if source['inherit'] and self.tenant!='organization' else ())

    def check(self, permission, targets):
        self.targets = sorted(set(self.targets).union(targets))
        require(self.auth.allowed(permission,targets), 'baseline_denied')

    def group(self, values, permission):
        ids = sequence(values,self.limit,1)
        require(all(resource_id(v) in self.roster for v in ids) and len(set(ids))==len(ids),'baseline_denied')
        self.check(permission,ids)
        return [self.roster[key] for key in ids]

    def run(self, op, payload):
        require(isinstance(op,str) and op in RIGHTS, 'unsupported_baseline_operation')
        require(isinstance(payload,dict) and len(encode(payload))<=65536,'input_limit')
        answer = self.dispatch(op,payload)
        require(len(encode(answer))<=262144,'result_limit')
        if op in MUTATIONS:
            require(len(encode(self.bank))<=900000,'workspace_capacity')
            self.stored.update(self.bank)
        return deepcopy(answer)

    def catalog(self):
        self.check('read',[])
        versions, drafts = [], []
        for ver in self.versions:
            if ver['tenant'] == 'organization' and self.tenant != 'organization':
                versions.append({'id':ver['definition']['id'],'tenant':'organization',
                                 'version':ver['version'],'active':True})
        for ver, row in self.bank['versions'].items():
            data = row['definition']
            if self.auth.allowed('read',_targets(data)):
                versions.append({'id':data['id'],'tenant':self.tenant,'version':ver,
                                 'active':self.bank['active'].get(data['id'])==ver})
        for row in self.bank['drafts'].values():
            if self.auth.allowed('read',row['targets']):
                drafts.append({k:row[k] for k in ('id','kind','name','state','digest','created_ms')})
        return {'tenant':self.tenant,'versions':versions,'drafts':drafts,'resource_limit':self.limit,
                'resources':[{'id':r['id'],'platform':r['platform'],'role':r['role']}
                             for r in self.roster.values() if self.auth.allowed('read',[r['id']])],
                'permissions':[perm for perm in ('administer','diagnose','approve','prepare')
                               if self.auth.allowed(perm,[])],
                'exceptions':[dict(ex,expired=ex['expires_ms']<=self.now) for ex in self.bank['exceptions']
                              if self.auth.allowed('read',[ex['resource']])],
                'git_available':'git_commit' in self.source}

    def version(self, ver):
        row = self.bank['versions'].get(digest(ver))
        require(row, 'baseline_denied')
        self.check('read',_targets(row['definition']))
        return row

    def _new(self, info, targets, permission='administer'):
        if 'definition' in info:
            data = info['definition']
            if not info.get('questions'):
                revision(data,self.tenant)
            targets = sorted(set(targets) | set(_targets(data)))
            require(all(t in self.roster for t in targets),'baseline_denied')
            info.update(kind='standard', name=data['id'])
        self.check(permission,targets)
        origin = self.auth.stamp(permission,targets)
        row = dict(info, id=uuid.uuid4().hex, origin=origin, created_ms=self.now,
                   state='pending',targets=targets)
        row['digest'] = fingerprint([self.tenant,row])
        require(len(self.bank['drafts']) < 256,'draft_capacity')
        self.bank['drafts'][row['id']] = row
        return _visible(row)

    def _review(self, op, payload):
        fields(payload,'id' if op=='review' else 'id digest confirmation decision')
        row = self.bank['drafts'].get(ident(payload['id']))
        require(row and row['state']=='pending','review_unavailable')
        self.check('approve',row['targets'])
        token = self.auth.confirmation(row)
        if op=='review':
            return dict(_visible(row),confirmation=token)
        require(payload['digest']==row['digest'] and hmac.compare_digest(digest(payload['confirmation']),token),
                'review_changed')
        choice = payload['decision']
        require(choice in ('approve','reject','request_evidence'), 'invalid_decision')
        if choice=='approve':
            require(not row.get('questions'), 'clarification_required')
            if row['kind']=='exception':
                ex = row['exception']
                self._exception_target(ex)
                self.bank['exceptions'].append(dict(ex,tenant=self.tenant,id=row['id'],approver=self.auth.actor,
                                                    approved_ms=self.now))
            else:
                item = revision(row['definition'],self.tenant)
                existing = self.bank['versions'].setdefault(item['version'],item)
                require(existing==item, 'immutable_version')
                row['version'] = item['version']
        row.update(state={'approve':'approved','reject':'rejected','request_evidence':'needs_evidence'}[choice],
                   reviewer=self.auth.actor,reviewed_ms=self.now)
        return _visible(row)

    def _exception_target(self, payload):
        fields(payload,'resource version rule reason expires_ms','service')
        target = self.group([payload['resource']], 'read')[0]
        text(payload['reason'],240)
        integer(payload['expires_ms'], self.now+1)
        rules = resolve(self.versions,target,payload.get('service'))['rules']
        require(any(r['version']==payload['version'] and r['id']==payload['rule'] for r in rules),
                'exception_rule_changed')

    def _draft(self, payload):
        kind = payload.get('kind')
        if kind=='reference':
            fields(payload,'name kind reference resource')
            scope = [payload['resource']]
            self.group(scope,'administer')
            ref = ident(payload['reference'])
            matches = [r for r in self.rows if r['resource']==scope[0] and r['id']==ref]
            require(ref in self.source['approved_references'] and len(matches)==1,'reference_denied')
            item = matches[0]
            require(item['kind']=='configuration' and item['complete']
                    and 0 <= self.now - item['observed_ms'] <= self.age, 'reference_incomplete')
            rules = [{'id':f'candidate-{i}','fact':key,'op':'equals','value':val,'mode':'advisory',
                      'severity':'medium','evidence':'configuration'}
                     for i,(key,val) in enumerate(sorted(item['facts'].items()),1)]
            return self._new({'definition':{'id':payload['name'],'rules':rules,'scope':{}},
                              'sources':{'reference':ref,'observed_ms':item['observed_ms']}},scope)
        fields(payload,'name kind reference text')
        if kind=='model':
            require(isinstance(payload['text'],str),'invalid_suggestion')
            info=model_candidate(payload['name'],payload['reference'],decode(payload['text'].encode(),32768))
        else:
            info = candidate(payload['name'],kind,payload['reference'],payload['text'])
        info.pop('state')
        return self._new(info,[])

    def _discover(self, op, payload):
        extra = 'group report' if op=='propose_discovery' else ''
        fields(payload,'name targets '+extra,'threshold minimum'+(' alternative' if extra else ''))
        targets = self.group(payload['targets'],'administer')
        report = discover(payload['name'],targets,self.rows,self.now,threshold=payload.get('threshold',80),
                          minimum=payload.get('minimum',2),max_age_ms=self.age)
        # A repeated live read has a new capture ID and time. Bind every selected
        # observation, including those outside the displayed examples. Re-evaluating
        # freshness still changes a known observation to unknown on expiry.
        sample=[]
        for target in sorted(targets,key=lambda t:t['id']):
            reader=Evidence(target,self.rows,self.now,self.age)
            facts=[]
            for kind,key in sorted(reader.index):
                if kind!='configuration':
                    continue
                item=reader.read(kind,key)
                sources=sorted((r['source'],r['complete']) for r in item.get('evidence',[]))
                facts.append([key,item['state'],item.get('value'),item.get('reason'),sources])
            sample.append([target,facts])
        origin=getattr(self.auth,'collection_stamp',{})
        stable={k:v for k,v in origin.items() if k!='expires_ms'}
        report['digest']=fingerprint([self.tenant,payload['name'],report['minimum'],report['threshold_percent'],
                                      stable,sample])
        if op=='discover':
            return report
        require(payload['report']==report['digest'],'discovery_changed')
        group = report['groups'][integer(payload['group'],0,len(report['groups'])-1)]
        doc = group['candidate']
        if 'alternative' in payload:
            doc = group['alternatives'][integer(payload['alternative'],0,len(group['alternatives'])-1)]
        require(doc,'insufficient_evidence')
        return self._new({'definition':doc,'sources':{'report':report['digest'],'observations':fingerprint(report),
                          'coverage':{k:group[k] for k in ('resources','patterns','limitations')}}},payload['targets'])

    def _history(self, rows):
        # Export-based reports retain their tenant and resource scope. Private
        # member reads require their original, still-current read entitlement.
        for row in rows:
            stamp=row.get('_reader')
            if stamp is None or getattr(self.auth,'historical',lambda _:False)(stamp):
                yield {k:v for k,v in row.items() if k!='_reader'}

    def _assess(self,payload):
        fields(payload,'targets','notify service')
        targets = self.group(payload['targets'],'diagnose')
        result = assess_group(self.versions,targets,self.rows,self.now,exceptions=self.bank['exceptions'],
                              service=payload.get('service'),limit=self.limit,max_age_ms=self.age)
        notify = sequence(payload.get('notify',list(EVENTS)),4)
        require(all(code in EVENTS for code in notify),'invalid_notification')
        history = self.bank['history']
        result['drift'], result['recommendations'] = [], []
        for row in result['reports']:
            items = history.setdefault(row['resource'],[])
            previous = next((r for r in self._history(reversed(items)) if r['service']==row['service']),None)
            if previous:
                result['drift'].append(compare_reports(previous,row,notify))
            result['recommendations'].extend(remediation(row))
            stamp=getattr(self.auth,'collection_stamp',None)
            items.append(dict(row,_reader=stamp) if stamp else row)
        return result

    def dispatch(self,op,payload):
        if 'service' in payload:
            text(ident(payload['service']))
        if op=='catalog':
            fields(payload,'')
            return self.catalog()
        if op=='inspect':
            fields(payload,'id')
            draft = self.bank['drafts'].get(ident(payload['id']))
            require(draft,'baseline_denied')
            self.check('read',draft['targets'])
            return _visible(draft)
        if op in ('review','decide'):
            return self._review(op,payload)
        if op=='draft':
            return self._draft(payload)
        if op=='propose':
            fields(payload,'definition','parent resolution')
            info, targets = {'definition':payload['definition'],'sources':{'kind':'manual'}}, []
            if 'parent' in payload:
                row = self.bank['drafts'].get(ident(payload['parent']))
                require(row and row['state'] in ('needs_evidence','pending') and row['kind']=='standard',
                        'parent_unavailable')
                self.check('administer',row['targets'])
                info['sources']={'parent':row['id'],'digest':row['digest'],'resolution':text(payload.get('resolution'))}
                targets = row['targets']
                row['state']='superseded'
            revision(info['definition'],self.tenant)
            return self._new(info,targets)
        if op=='import_git':
            fields(payload,'')
            self.check('administer',[])
            require(self.git and self.source.get('git_commit'),'git_unavailable')
            return self._new({'definition':self.git,'sources':{'commit':self.source['git_commit']}},[])
        if op=='activate':
            fields(payload,'version previous')
            item = self.version(payload['version'])
            self.check('administer',_targets(item['definition']))
            name = item['definition']['id']
            require(payload['previous']==self.bank['active'].get(name),'activation_changed')
            self.bank['active'][name] = item['version']
            require(len(self.bank['active'])<=32,'active_limit')
            return {'active':item['version'],'id':name}
        if op=='export':
            fields(payload,'version')
            for item in self.versions:
                if item['tenant']=='organization' and item['version']==payload['version']:
                    self.check('read',[])
                    return revision(item['definition'],'organization')
            return self.version(payload['version'])
        if op=='diff':
            fields(payload,'before after')
            a,b = (self.version(payload[k])['definition'] for k in ('before','after'))
            require(a['id']==b['id'],'different_standards')
            return {'changes':_differences(a,b)}
        if op in ('discover','propose_discovery'):
            return self._discover(op,payload)
        if op=='resolve':
            fields(payload,'resource','service')
            target = self.group([payload['resource']],'read')[0]
            return resolve(self.versions,target,payload.get('service'))
        if op=='exception':
            self._exception_target(payload)
            return self._new({'kind':'exception','name':payload['rule'],'exception':payload},
                             [payload['resource']],'prepare')
        if op=='assess':
            return self._assess(payload)
        if op=='history':
            fields(payload,'resource','before limit')
            self.group([payload['resource']],'read')
            items = list(self._history(self.bank['history'].get(payload['resource'],[])))
            end = integer(payload.get('before',len(items)),0,len(items))
            limit = integer(payload.get('limit',24),1,32)
            # An absolute offset stays valid when a new report is appended.
            start, size = end, 0
            while start > max(0,end-limit):
                size += len(encode(items[start-1]))+1
                if size > 261900:
                    break
                start -= 1
            require(start<end or not end, 'result_limit')
            return {'reports':items[start:end], 'earlier':start or None, 'total':len(items)}
        if op=='prepare':
            fields(payload,'targets request answers','resource service')
            targets = self.group(payload['targets'],'prepare')
            return prepare(self.versions,targets,self.rows,self.now,payload['request'],payload['answers'],
                           target_id=payload.get('resource'),service_id=payload.get('service'),
                           max_age_ms=self.age,exceptions=self.bank['exceptions'])
        raise Error('unsupported_baseline_operation')
