"""Resource-only demands for the shared evidence broker. No command or endpoint input."""
from __future__ import annotations

from copy import deepcopy
import re

from .evidence import Evidence, resource, validate
from .schema import (capture_id, digest, encode, fields, ident, integer, require, resource_id,
                     safe, sequence, text)

# Hints can point to a field but cannot establish compliance or an execution target.
KINDS = {'baseline.memory':'configuration', 'baseline.inventory':'inventory',
         'baseline.discovery':'inventory', 'baseline.backup':'configuration',
         'baseline.configuration':'configuration', 'baseline.operational':'operational'}
OPERATIONS = {'assess', 'prepare', 'discover', 'propose_discovery'}


def _names(values):
    names = [text(ident(x)) for x in sequence(values, 64, 1)]
    require(len(names)==len(set(names)), 'duplicate_field')
    return sorted(names)


class Contract:
    """Trusted host contract for non-flow consumers of the Spec 290 broker."""

    def __init__(self, common):
        self.common = common

    def profile(self, doc):
        fields(doc, 'schema id subject tenant vrf entry mode limits operations expires_ms resources bindings archive',
               'engine_sha256 baseline_sha256')
        integer(doc['schema'], 1, 1)
        for k in ('id','subject','tenant','vrf'):
            text(ident(doc[k]))
        require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',doc['id']), 'invalid_profile')
        for key in ('engine_sha256','baseline_sha256'):
            if key in doc:
                digest(doc[key])
        integer(doc['expires_ms'], 1)
        require(doc['mode'] in ('replay','adaptive'), 'invalid_mode')
        ops = sequence(doc['operations'], len(OPERATIONS), 1)
        require(all(type(op) is str and op in OPERATIONS for op in ops)
                and len(set(ops))==len(ops), 'invalid_operation')
        fields(doc['limits'],' '.join(self.common.LIMITS))
        for key, maximum in self.common.LIMITS.items():
            integer(doc['limits'][key], {'seconds':1,'age_ms':1,'tokens':128}.get(key,0), maximum)
        resources = doc['resources']
        require(isinstance(resources,dict) and 1<=len(resources)<=64 and doc['entry'] in resources,
                'invalid_population')
        for key, value in resources.items():
            text(resource_id(key))
            fields(value,'platform context')
            text(ident(value['platform']))
            text(ident(value['context']))
        registry = {}
        for b in sequence(doc['bindings'],384,1):
            fields(b, 'resource capability integration tool commands tools adapter fields','member')
            key=b['resource'],b['capability']
            require(key[0] in resources and key[1] in KINDS and key not in registry,'invalid_binding')
            registry[key]=b
            text(ident(b['tool']))
            text(ident(b['integration']))
            _names(b['fields'])
            integer(b['commands'],0,self.common.LIMITS['commands'])
            integer(b['tools'],1,self.common.LIMITS['tools'])
            if b['adapter']=='archive':
                require('member' not in b and b['commands']==0, 'invalid_archive')
            elif b['adapter']=='memory':
                require(key[1]=='baseline.memory' and b['tool']=='memory_get_facts'
                        and b['tools']==1 and b['commands']==0, 'invalid_memory')
            else:
                require(b['adapter']=='fact' and key[1]!='baseline.memory'
                        and re.fullmatch(r'(?:read|get|lookup|resolve)_[a-z][a-z0-9_]{0,60}',b['tool']),
                        'invalid_read_tool')
            if 'member' in b:
                self.common.label(b['member'],re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,199}'))
        for item in sequence(doc['archive'],512):
            q=self.check_demand(doc,item['query'])
            self.observation(item,registry[q['resource'],q['capability']],q,item['observed_ms'],0)
        require(len(encode(doc))<=4194304, 'profile_limit')
        return deepcopy(doc)

    def demand(self, doc, binding, operation, names):
        names=_names(names)
        require(binding in doc['bindings'] and operation in doc['operations']
                and set(names)<=set(binding['fields']), 'field_denied')
        unit=binding['resource']
        return dict(tenant=doc['tenant'],vrf=doc['vrf'],context=doc['resources'][unit]['context'],
                    resource=unit,capability=binding['capability'],flow=None,direction='resource',
                    selectors=dict(operation=operation,fields=names))

    def check_demand(self, doc, q):
        fields(q,'tenant vrf context resource capability flow direction selectors')
        sel=fields(q['selectors'],'operation fields')
        matches=[b for b in doc['bindings'] if (b['resource'],b['capability'])==(q['resource'],q['capability'])]
        require(len(matches)==1, 'unregistered_field_source')
        expected=self.demand(doc,matches[0],sel['operation'],sel['fields'])
        require(encode(expected)==encode(q),'demand_mismatch')
        return expected

    def observation(self, item, binding, query, now_ms, max_age_ms):
        fields(item, 'query integration tool capture observed_ms classification quality fact')
        require(encode(item['query'])==encode(query)
                and item['integration']==binding['integration'] and item['tool']==binding['tool']
                and item['quality'] in self.common.QUALITIES and len(encode(item))<=12288, 'invalid_receipt')
        require(0<=now_ms-integer(item['observed_ms'],1)<=max_age_ms,'stale_evidence')
        # memory_get_facts uses a digest reference generated by the local adapter.
        if binding['adapter']=='memory':
            require(re.fullmatch(r'(?:memory|absent)-[0-9a-f]{64}',ident(item['capture'])), 'invalid_capture')
        else:
            capture_id(item['capture'])
        cap=query['capability']
        cls=item['classification']
        require(cls in ('configuration','operational','historical'), 'invalid_class')
        if cap=='baseline.memory':
            require(cls=='historical' and item['quality']!='complete', 'historical_only')
        else:
            require(cls!='historical' and (cap!='baseline.operational' or cls=='operational'),'invalid_class')
        if item['quality'] not in ('complete','partial'):
            require(item['fact']=={},'ambiguous_observation')
            return deepcopy(item)
        result=fields(item['fact'],'values absent')
        require(isinstance(result['values'],dict),'invalid_projection')
        present=set(result['values'])
        absent=sequence(result['absent'],64)
        expected=set(query['selectors']['fields'])
        require(all(type(k) is str for k in absent) and len(absent)==len(set(absent))
                and not present.intersection(absent) and present.union(absent)<=expected, 'overbroad_projection')
        require((present.union(absent)==expected if item['quality']=='complete' else not absent),
                'coverage_mismatch')
        # Validate before the member signs, audits or stores the receipt.
        safe(result)
        if cap!='baseline.memory':
            validate(_row(item))
        return deepcopy(item)


def _row(item):
    q=item['query']
    return dict(id=item['capture'],resource=q['resource'],tenant=q['tenant'],source=item['integration'],
                kind=KINDS[q['capability']],observed_ms=item['observed_ms'],complete=item['quality']=='complete',
                facts=item['fact']['values'],covered=item['fact']['absent'])


def _eligible(target,doc):
    key=target['id']
    entry=doc['resources'].get(key)
    attrs=target.get('attributes',{})
    vrf=attrs.get('vrf',doc['vrf'])
    require(target['tenant']==doc['tenant'] and entry and target['platform']==entry['platform']
            and attrs.get('context',entry['context'])==entry['context']
            and vrf==doc['vrf'], 'resource_scope_mismatch')


def collect(broker, targets, rows, operation, needed, max_age_ms):
    """Prefer fresh local facts, then exact archives, then missing fields through approved reads.

    The host computes needed from active policy. Discovery uses its explicit reviewed
    field set. No device, command or attribute can be learned through an unbound key.
    """
    doc=broker.doc
    require(isinstance(broker.contract,Contract) and operation in doc['operations'],'baseline_denied')
    targets=[resource(r) for r in sequence(targets,64,1)]
    require(len({r['id'] for r in targets})==len(targets),'invalid_population')
    for target in targets:
        _eligible(target,doc)
    age=broker.age=min(broker.age,integer(max_age_ms,1,86400000))
    rows=deepcopy(sequence(rows,512))
    notes={'gaps':[], 'citations':[], 'hints':[]}
    for target in targets:
        device=target['id']
        # A complete approved archive can cover the same field as a remote
        # memory, discovery or device call. Prefer the local receipt in all cases.
        for cap,kind in sorted(KINDS.items(),key=lambda pair:
                               broker.bindings.get((device,pair[0]),{}).get('adapter')!='archive'):
            binding=broker.bindings.get((device,cap))
            if not binding:
                continue
            keys=set(binding['fields'])
            if needed is not None:
                keys.intersection_update(needed.get(device,{}).get(kind,()))
            reader=Evidence(target,rows,broker.clock(),age)
            missing=[]
            for key in sorted(keys):
                current=reader.read(kind,key)
                if current['state']=='conflict':
                    notes['gaps'].append(dict(resource=device,capability=cap,fields=[key],reason='conflicting_sources'))
                elif current['state']=='unknown':
                    missing.append(key)
            if not missing:
                continue
            q=broker.contract.demand(doc,binding,operation,missing)
            item,reason=broker.resolve(q)
            if reason or item['quality'] not in ('complete','partial'):
                notes['gaps'].append(dict(resource=device,capability=cap,fields=missing,
                                          reason=reason or item['quality']))
                continue
            citation=dict(resource=device,capability=cap,integration=item['integration'],tool=item['tool'],
                          capture=item['capture'],observed_ms=item['observed_ms'],quality=item['quality'],
                          context=q['context'],vrf=q['vrf'],fields=missing)
            if cap=='baseline.memory':
                notes['hints'].append(citation)
                continue
            notes['citations'].append(citation)
            row=validate(_row(item))
            if not row['complete']:
                notes['gaps'].append(dict(resource=device,capability=cap,fields=missing,reason='partial'))
                continue
            require(len(rows)<512,'evidence_limit')
            rows.append(row)
            if kind=='inventory':
                attrs=target.setdefault('attributes',{})
                require(not set(row['covered']).intersection(attrs),'inventory_conflict')
                for key,value in row['facts'].items():
                    require(key not in attrs or encode(attrs[key])==encode(value),'inventory_conflict')
                    attrs[key]=value
                _eligible(target,doc)
    broker.verify_disclosure()
    notes.update(budget=broker.budget.as_dict(),accounting=dict(broker.stats))
    notes['budget']['elapsed_ms']=int(notes['budget'].pop('seconds')*1000)
    require(len(encode(notes))<=4*broker.budget.max_result_tokens,'result_limit')
    return targets,rows,notes
