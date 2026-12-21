"""Conditional, type-checked service proposals. No command execution or templating language."""
from __future__ import annotations

from copy import deepcopy
import re

from .assessment import assess
from .evidence import Evidence, MAX_AGE, resource
from .policy import ios_fact, resolve, revision
from .schema import (Error, TYPES, encode, fields, fingerprint, ident, integer, literal,
                     require, safe, sequence, text, typed)

CHARACTERS = {'upper': r'[A-Z]+', 'lower': r'[a-z]+', 'alnum': r'[A-Za-z0-9]+',
              'upper_digits': r'[A-Z0-9]+', 'digits': r'[0-9]+', 'label': r'[A-Za-z0-9_.-]+'}


def _condition(spec, known=None):
    cond = fields(spec.get('when', {}), '', ' '.join(known)) if known is not None else spec.get('when', {})
    require(isinstance(cond, dict) and len(cond) <= 8, 'invalid_condition')
    for key, value in cond.items():
        ident(key)
        literal(value)


def _active(spec, values):
    return all(k in values and encode(values[k]) == encode(v) for k,v in spec.get('when', {}).items())


def _convention(spec):
    fields(spec, 'parts separator', 'prefix suffix')
    require(spec['separator'] in ('-', '_', '.', '/', ':'), 'invalid_separator')
    for edge in ('prefix','suffix'):
        if edge in spec:
            ident(spec[edge])
    for part in sequence(spec['parts'], 16, 1):
        fields(part, '', 'field literal min max chars optional values when')
        require(('field' in part) != ('literal' in part), 'invalid_part')
        ident(part['field'] if 'field' in part else part['literal'])
        integer(part.get('max', 32), integer(part.get('min', 1), 1, 64), 64)
        require(ident(part.get('chars','label')) in CHARACTERS and type(part.get('optional',False)) is bool,
                'invalid_part')
        if 'values' in part:
            for v in sequence(part['values'], 32, 1):
                ident(v)
        _condition(part)


def render_name(spec, values):
    """Render the exact approved component order. No user-supplied regular expressions."""
    _convention(spec)
    parts = []
    for part in spec['parts']:
        require(all(k in values for k in part.get('when', {})), 'missing_name_condition')
        if not _active(part, values):
            continue
        val = part['literal'] if 'literal' in part else values.get(part['field'])
        if val is None and part.get('optional'):
            continue
        require(type(val) in (str,int), 'missing_name_field')
        val = str(val)
        require(part.get('min',1) <= len(val) <= part.get('max',32)
                and re.fullmatch(CHARACTERS[part.get('chars','label')], val)
                and spec['separator'] not in val and ('values' not in part or val in part['values']), 'invalid_name')
        parts.append(val)
    require(parts, 'empty_name')
    return text(spec.get('prefix','') + spec['separator'].join(parts) + spec.get('suffix',''), 128)


def check_type(param):
    kind = param['type']
    require(kind in TYPES and type(param.get('required',False)) is bool, 'invalid_type')
    if kind == 'enum':
        for choice in sequence(param.get('choices'), 64, 1):
            literal(choice)
    else:
        require('choices' not in param, 'invalid_choices')
    if 'min' in param or 'max' in param:
        require(kind in ('integer','asn'), 'invalid_range')
        integer(param.get('max',4294967295), integer(param.get('min',0)), 4294967295)
    if 'default' in param:
        typed(param['default'], param)


def check_services(names, services):
    for key, spec in names.items():
        ident(key)
        _convention(spec)
    service_ids = set()
    for svc in sequence(services,16):
        fields(svc, 'id aliases parameters outputs verify rollback', 'names_for unique depends workflow')
        require(ident(svc['id']) not in service_ids, 'duplicate_service')
        service_ids.add(svc['id'])
        for alias in sequence(svc['aliases'],16,1):
            text(alias,64)
        known = set()
        for param in sequence(svc['parameters'],48,1):
            fields(param, 'id type', 'required min max choices default when inventory fact')
            key = ident(param['id'])
            require(key not in known and key not in ('tenant','resource','service'), 'invalid_parameter')
            check_type(param)
            _condition(param, known)
            require(len({'fact','inventory','default'} & param.keys()) <= 1, 'ambiguous_source')
            for field in ('fact','inventory'):
                if field in param:
                    ident(param[field])
            known.add(key)
        for key in ('outputs','names_for','unique'):
            require(isinstance(svc.get(key,{}),dict), 'invalid_mapping')
        outputs, naming = svc['outputs'], svc.get('names_for', {})
        require((outputs or naming or svc.get('workflow')) and not set(outputs).intersection(naming),
                'invalid_output')
        for field, key in outputs.items():
            ident(field)
            require(ident(key) in known, 'unknown_parameter')
        for field, key in naming.items():
            ident(field)
            require(ident(key) in names, 'unknown_name')
            for part in names[key]['parts']:
                require('field' not in part or part['field'] in known, 'unknown_parameter')
                _condition(part, known)
        for field, fact in svc.get('unique', {}).items():
            require(field in outputs or field in naming, 'invalid_unique_field')
            ident(fact)
        for item in sequence(svc.get('depends', []),16):
            ident(item)
        for key in ('verify','rollback'):
            for step in sequence(svc[key],16,1):
                text(step)
        if 'workflow' in svc:
            from .workflow import check_binding
            check_binding(svc['workflow'], known | set(naming) | {'resource'})


def _questions(items, **scope):
    return dict(state='questions', validated=False, authorized=False, questions=items, **scope)


def _select(versions, targets, request, answers, target_id, service_id):
    # Only the authorized roster may supply device identities and tenant associations.
    # The generic phrasing "for a customer" has no customer identifier.
    # Match an entire explicit name to avoid routing "ACME West" to "ACME".
    match = re.search(r'\bfor\s+(.+)$', request.rstrip('.!?'), re.I)
    requested = match[1].strip() if match else ''
    if requested.casefold() in ('a customer','the customer','customer'):
        requested = ''
    else:
        requested = re.sub(r'^customer\s+', '', requested, flags=re.I)
    customer = answers.get('customer')
    if customer is not None:
        text(customer,128)
    if requested and customer and requested.casefold() != customer.casefold():
        return _questions([{'field':'customer','reason':'conflicting_selection'}])
    customer = customer or requested
    possible = []
    for raw in targets:
        target = resource(raw)
        if target_id and target['id'] != target_id:
            continue
        account = target.get('attributes',{}).get('customer')
        if customer and (not isinstance(account,str) or account.casefold()!=customer.casefold()):
            continue
        possible.append(target)
    if not possible:
        return _questions([{'field':'resource','reason':'no_authorized_match'}])
    if len(possible) > 1:
        accounts = [r.get('attributes',{}).get('customer') for r in possible]
        if not customer and all(isinstance(v,str) for v in accounts) and len(set(accounts)) > 1:
            return _questions([{'field':'customer','reason':'select_authorized_value',
                                'choices':sorted(set(accounts))}])
        return _questions([{'field':'resource','reason':'select_authorized_value',
                            'choices':sorted(t['id'] for t in possible)}])
    target = possible[0]
    return target, _service(versions,target,request,service_id)


def _service(versions,target,request,service_id):
    choices, available = set(), set()
    for item in sequence(versions,64):
        if item['tenant'] not in (target['tenant'],'organization'):
            continue
        checked = revision(item['definition'], item['tenant'])
        require(checked['version'] == item['version'], 'revision_mismatch')
        for svc in checked['definition'].get('services',[]):
            matches = any(re.search(r'(?<!\w)' + re.escape(a) + r'(?!\w)', request, re.I)
                          for a in svc['aliases'])
            if not matches and svc['id'] != service_id:
                continue
            if svc['id'] in resolve(versions,target,svc['id'])['services']:
                available.add(svc['id'])
                if matches:
                    choices.add(svc['id'])
    if service_id:
        if choices and service_id not in choices:
            return _questions([{'field':'service','reason':'conflicting_selection','choices':sorted(choices)}])
        choices = available.intersection([service_id])
    if len(choices) != 1:
        return _questions([{'field':'service','reason':'select_applicable_service','choices':sorted(choices)}])
    return choices.pop()


def _parameters(spec, target, reader, answers):
    questions, values, sources, provenance, editable = [], {}, {}, {}, {}
    # Customer may have been needed only to disambiguate the selected device.
    require(set(answers) <= {p['id'] for p in spec['parameters']} | {'customer'}, 'unknown_parameter')
    for param in spec['parameters']:
        key = param['id']
        if not _active(param, values):
            continue
        supplied = answers.get(key)
        value, source = supplied, 'user'
        if 'fact' not in param and 'inventory' not in param:
            editable[key] = {k:v for k,v in param.items() if k in ('type','min','max','choices','required','when')}
        if 'inventory' in param:
            field = param['inventory']
            trusted = target.get('attributes',{}).get(field)
            if trusted is not None:
                choices = trusted if isinstance(trusted, list) and param['type'] != 'prefixes' else [trusted]
                if len(choices) > 1:
                    editable[key] = {'type':param['type'],'choices':choices}
                if len(choices) == 1 and supplied is None:
                    value, source = choices[0], 'inventory'
                elif supplied is None or encode(supplied) not in map(encode, choices):
                    questions.append({'field': key, 'reason':'select_authorized_value', 'choices':choices})
                    continue
                else:
                    source = 'confirmed_inventory'
            elif param.get('required') or supplied is not None:
                questions.append({'field':key,'reason':'inventory_required'})
                continue
        elif 'fact' in param:
            fact = reader.read('configuration',param['fact'])
            if fact['state'] != 'known' or (supplied is not None and encode(supplied) != encode(fact['value'])):
                questions.append({'field':key,'reason':'evidence_required'})
                continue
            value, source, provenance[key] = fact['value'], 'configuration', fact['evidence']
        elif value is None and 'default' in param:
            value, source = param['default'], 'baseline'
        if value is None and not param.get('required'):
            continue
        try:
            require(value is not None, 'required')
            values[key] = typed(value,param)
            sources[key] = source
        except Error as exc:
            questions.append({'field':key,'reason':exc.code, 'type':param['type'],
                              **({'choices':param['choices']} if 'choices' in param else {})})
    return values, sources, provenance, questions, editable


def _ordinary(request):
    """Match one complete management request. Preserve case in the optional resource ID."""
    body=text(request,512).strip().removesuffix('.')
    match=re.fullmatch(r'(.+?) on ([\w.:/-]+)',body,re.I)
    resource_name=None
    if match:
        body,resource_name=match.groups()
    body=body.lower()
    ssh=re.fullmatch(r'(?:set|configure|use) (?:ip )?ssh (?:to )?version ([12])',body)
    http=re.fullmatch(r'(disable|enable) http(?: server)?',body)
    addition=re.fullmatch(r'(?:add|configure) ((?:ntp server|logging host) [0-9.]+)',body)
    if ssh:
        return 'ssh.version',int(ssh[1]),resource_name
    if http:
        return 'http.enabled',http[1]=='enable',resource_name
    if addition:
        pair=ios_fact(addition[1])
        if pair:
            return (*pair,resource_name)
    return None


def requirements(versions,targets,request,answers,service_id=None):
    """Read only approved inputs, current obligations and relevant before-state fields."""
    require(isinstance(safe(answers),dict))
    ordinary=_ordinary(request)
    needs={target['id']:{} for target in targets}
    for target in targets:
        required=needs[target['id']]
        if ordinary:
            fact,_,selected=ordinary
            if (selected and selected!=target['id']) or answers or service_id or (not selected and len(targets)>1):
                continue
            policy=resolve(versions,target)
            if not any(r['fact']==fact and r['evidence']=='configuration' for r in policy['rules']):
                continue
        else:
            name=_service(versions,target,request,service_id)
            if isinstance(name,dict):
                continue
            policy=resolve(versions,target,name)
            spec=policy['services'][name]
            require(set(answers)<= {p['id'] for p in spec['parameters']}|{'customer'},'unknown_parameter')
            config=required.setdefault('configuration',set())
            config.update(spec.get('depends',[]))
            config.update(spec.get('names_for',{}))
            known={}
            enabled=set()
            for param in spec['parameters']:
                key=param['id']
                if not _active(param,known):
                    continue
                enabled.add(key)
                if 'inventory' in param:
                    field=param['inventory']
                    value=target.get('attributes',{}).get(field)
                    if value is None:
                        required.setdefault('inventory',set()).add(field)
                    elif isinstance(value,list) and param['type']!='prefixes':
                        supplied=answers.get(key)
                        value=value[0] if len(value)==1 else supplied if supplied in value else None
                elif 'fact' in param:
                    config.add(param['fact'])
                    continue
                else:
                    value=answers.get(key,param.get('default'))
                if value is not None:
                    known[key]=typed(value,param)
            config.update(key for key,ref in spec['outputs'].items() if ref in enabled)
            config.update(other for key,other in spec.get('unique',{}).items() if key in config)
        if policy['conflicts']:
            required.clear()
            continue
        for rule in policy['rules']:
            required.setdefault(rule['evidence'],set()).add(rule['fact'])
    return needs


def _management(versions,targets,evidence,now,intent,answers,target_id,service_id,exceptions,max_age_ms):
    key,value,selected=intent
    if answers or service_id or (selected and target_id and selected!=target_id):
        return _questions([{'field':'request','reason':'conflicting_selection'}])
    requested=selected or target_id
    possible=[resource(r) for r in targets if not requested or r['id']==requested]
    if len(possible)!=1:
        return _questions([{'field':'resource','reason':'select_authorized_value' if possible else 'no_authorized_match',
                            'choices':sorted(r['id'] for r in possible)}])
    target=possible[0]
    rules=resolve(versions,target)['rules']
    applicable=[r for r in rules if r['evidence']=='configuration' and r['fact']==key]
    reader=Evidence(target,evidence,now,max_age_ms)
    current=reader.read('configuration',key)
    blockers=[]
    if not applicable:
        blockers.append({'fact':key,'reason':'no_applicable_standard'})
    if key in ('ntp.servers','logging.hosts'):
        previous=current.get('value',[])
        try:
            sequence(previous,64)
            require(value in previous or len(previous)<64,'input_limit')
            for entry in previous:
                typed(entry,{'type':'ipv4'})
        except Error:
            return _questions([{'field':key,'reason':'evidence_required'}])
        value=previous if value in previous else [*previous,value]
    desired={key:value}
    primary=applicable[0] if applicable else {}
    detail=dict(resource=target['id'],tenant=target['tenant'],service='Management',
                baseline=primary.get('baseline','No applicable standard'),version=primary.get('version'),
                parameters=desired,sources={key:'request'},provenance={key:current.get('evidence',[])},editable={})
    spec=dict(verify=['Read back '+key+' and recheck management access and policy.'],
              rollback=['Restore the reviewed before-state of '+key+' and verify access.'])
    return _validate(versions,target,evidence,now,exceptions,max_age_ms,reader,spec,None,detail,desired,blockers)


def prepare(versions, targets, evidence, now, request, answers, *, target_id=None, service_id=None,
            exceptions=(), max_age_ms=MAX_AGE):
    """Recompute from current policy and authorized observations on every turn."""
    text(request,512)
    require(isinstance(safe(answers),dict))
    sequence(targets,64,1)
    require(len({r['tenant'] for r in targets})==1 and len({r['id'] for r in targets})==len(targets),
            'invalid_population')
    ordinary=_ordinary(request)
    if ordinary:
        return _management(versions,targets,evidence,now,ordinary,answers,target_id,service_id,exceptions,max_age_ms)
    choice = _select(versions,targets,request,answers,target_id,service_id)
    if isinstance(choice,dict):
        return choice
    target, name = choice
    if isinstance(name,dict):
        return name
    policy = resolve(versions,target,name)
    spec = policy['services'][name]
    scope = {'resource':target['id'], 'tenant':target['tenant'], 'service':name,
             'baseline':spec['baseline'],'version':spec['version']}
    if policy['conflicts']:
        return dict(scope,state='conflict',conflicts=policy['conflicts'],validated=False,authorized=False)
    reader = Evidence(target,evidence,now,max_age_ms)
    values,sources,provenance,questions,editable = _parameters(spec,target,reader,answers)
    detail = dict(scope,parameters=values,sources=sources,provenance=provenance,editable=editable)
    if questions:
        return _questions(questions, **detail)
    desired = {k:values[v] for k,v in spec['outputs'].items() if v in values}
    try:
        for field, pattern in spec.get('names_for',{}).items():
            desired[field] = render_name(spec['names'][pattern],values)
    except Error as exc:
        return _questions([{'field':field,'reason':exc.code}], **detail)
    return _validate(versions,target,evidence,now,exceptions,max_age_ms,reader,spec,name,detail,desired,[])


def _validate(versions,target,evidence,now,exceptions,max_age_ms,reader,spec,name,detail,desired,blockers):
    values=detail['parameters'] if name else target.get('attributes',{})
    checks, diff = {}, []
    def observe(key):
        checks[key] = reader.read('configuration',key)
        return checks[key]
    for key in spec.get('depends',[]):
        item = observe(key)
        if item.get('value') is not True:
            blockers.append({'fact':key,'reason':'dependency_unverified'})
    for field, fact in spec.get('unique',{}).items():
        if field not in desired:
            continue
        allocated = observe(fact).get('value')
        if not isinstance(allocated,list):
            blockers.append({'fact':fact,'reason':'allocation_unknown'})
        elif encode(desired[field]) in map(encode,allocated):
            blockers.append({'fact':fact,'reason':'resource_conflict'})
    for key, value in sorted(desired.items()):
        item = observe(key)
        if item['state'] not in ('known','absent'):
            blockers.append({'fact':key,'reason':'baseline_unavailable'})
        if encode(item.get('value')) != encode(value):
            diff.append({'fact':key,'before':item.get('value'),'after':value,'presence':item['state']})
    report = assess(versions,target,evidence,now,exceptions=exceptions,service=name,
                    max_age_ms=max_age_ms,proposed=desired,attributes=values)
    if not report['satisfied']:
        blockers.append({'reason':'validation_incomplete'})
    workflow = None
    if spec.get('workflow'):
        from .workflow import map_inputs
        try:
            variables = {**values, 'resource':target['id']}
            variables.update({key:desired[key] for key in spec.get('names_for',{})})
            workflow = map_inputs(spec['workflow'],variables)
        except Error as exc:
            blockers.append({'reason':exc.code})
    expected = {}
    for kind, key in reader.index:
        if kind == 'configuration':
            fact = reader.read(kind, key)
            expected[key] = [fact['state'], fact.get('value')]
    expected.update({key: ['known', val] for key, val in desired.items()})
    proposal = dict(detail,proposed=desired,validation=report,diff=diff,blockers=blockers,
                    expected_configuration_digest=fingerprint(expected),
                    dependencies=spec.get('depends',[]),observations=checks,verify=spec['verify'],
                    rollback=spec['rollback'],workflow=workflow,resource_digest=fingerprint(target),
                    validated=not blockers,authorized=False,state='blocked' if blockers else 'validated_proposal')
    proposal['digest'] = proposal_digest(proposal)
    return proposal


def proposal_digest(proposal):
    # A check time is not an input. Evidence timestamps and active exceptions ARE bound.
    bound = deepcopy(proposal)
    bound.pop('digest', None)
    bound['validation'].pop('assessed_ms')
    return fingerprint(bound)
