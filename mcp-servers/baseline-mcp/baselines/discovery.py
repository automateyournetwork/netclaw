"""Population statistics for independent review. Frequent does not imply required."""
from __future__ import annotations

from collections import defaultdict

from .evidence import Evidence, MAX_AGE, resource
from .policy import definition
from .schema import Error, encode, fingerprint, ident, integer, require, sequence, typed


def _variable(values):
    for kind in ('ipv4', 'prefixes', 'integer', 'boolean', 'label', 'text'):
        try:
            for v in values:
                typed(v,{'type':kind})
        except Error:
            continue
        return kind
    return None


def _pattern(rows, key, minimum, threshold):
    grouped, citations, values = defaultdict(list), [], {}
    for reader in rows:
        obs = reader.read('configuration',key)
        if obs['state'] != 'known':
            continue
        code = encode(obs['value'])
        grouped[code].append(reader.target['id'])
        values[code] = obs['value']
        citations.extend(obs['evidence'])
    ranked = sorted(grouped, key=lambda code:(-len(grouped[code]),code))
    covered = sum(map(len,grouped.values()))
    common = [code for code in ranked if len(grouped[code]) >= minimum
              and len(grouped[code])*100 >= threshold*covered]
    leader = grouped[ranked[0]] if ranked else []
    classification = 'insufficient'
    if len(common)>1:
        classification = 'alternatives'
    elif common:
        classification = 'recurring'
    elif covered >= minimum and len(ranked)>1:
        classification = 'variable'
    stats = {'covered':covered,'unknown':len(rows)-covered,'matched':len(leader),
             'deviations':covered-len(leader),'distinct_values':len(values),
             'prevalence_percent':(100*len(leader)//covered if covered else None),
             'classification':classification,
             'examples':{'matches':leader[:3],'deviations':[d for code in ranked[1:] for d in grouped[code]][:3]},
             'sources':sorted({c['source'] for c in citations}),
             'oldest_ms':min((c['observed_ms'] for c in citations),default=None),
             'newest_ms':max((c['observed_ms'] for c in citations),default=None)}
    return stats, [values[code] for code in common], list(values.values())


def _candidate(name, scope, rows, minimum, threshold):
    keys = sorted({key for reader in rows for kind,key in reader.index if kind=='configuration'})
    require(len(keys) <= 64, 'discovery_limit')
    stats, rules, variables, mapping, choices = {}, [], [], {}, []
    for i,key in enumerate(keys,1):
        result, common, values = _pattern(rows,key,minimum,threshold)
        stats[key] = result
        for pos,val in enumerate(common,1):
            proposal = {'id':f'candidate-{i}', 'fact':key,'mode':'advisory','severity':'medium',
                        'evidence':'configuration','op':'equals','value':val}
            if len(common) == 1:
                rules.append(proposal)
            else:
                choices.append(definition({'id':f'{name}-{i}-{pos}', 'scope':scope, 'rules':[proposal]}))
        if result['classification'] == 'variable':
            kind = _variable(values)
            if kind:
                var = 'input_' + str(i)
                variables.append({'id':var,'type':kind,'required':result['covered']==len(rows)})
                mapping[key] = var
    suggestion = {'id':name,'scope':scope,'rules':rules}
    if variables:
        require(len(variables) <= 48, 'discovery_limit')
        service = scope.get('service','reviewed-service')
        suggestion['services'] = [{'id':service,'aliases':[service], 'parameters':variables,
                                   'outputs':mapping,'depends':[],
                                   'verify':['Check resource ownership and read back all proposed fields'],
                                   'rollback':['Restore the exact approved pre-change values']}]
    return {'scope':scope,'resources':len(rows),'patterns':stats,'alternatives':choices,
            'candidate':definition(suggestion) if variables or rules else None,
            'limitations':['Prevalence alone cannot establish policy or correctness.',
                           'Shared source templates can correlate samples. Review variable dependencies before approval.']}


def discover(name, targets, evidence, now, *, minimum=2, threshold=80, max_age_ms=MAX_AGE):
    ident(name)
    integer(minimum,2,64)
    integer(threshold,1,100)
    targets = [resource(t) for t in sequence(targets,64,1)]
    require(len({t['id'] for t in targets})==len(targets) and len({t['tenant'] for t in targets})==1,
            'invalid_population')
    groups = defaultdict(list)
    for target in sorted(targets,key=lambda t:t['id']):
        service = target.get('attributes',{}).get('service')
        groups[(target['platform'],target['role'],ident(service) if service else '')].append(
            Evidence(target,evidence,now,max_age_ms))
    result = []
    for (platform, role, service), rows in sorted(groups.items()):
        scope = {'platform':platform,'role':role,**({'service':service} if service else {})}
        slug = name[:52]+'-'+fingerprint(scope)[:12]
        result.append(_candidate(slug,scope,rows,minimum,threshold))
    return {'state':'draft','tenant':targets[0]['tenant'],'minimum':minimum,
            'threshold_percent':threshold,'groups':result}
