"""Operator-side projection of authorized, previously captured MCP records.

Use only after authenticating the collection source and binding the original invocation
to the tool result and optional raw capture. Never expose this function as a model tool.
"""
from .evidence_adapters import asa_command, asa_read, checked_response, ios_route, check, ObservationError
from .evidence_contract import check_demand, digest, fields, label, observation
from .route_evidence import Capture, Invocation, reconcile


def archived_read(doc, query, envelope, *, now_ms):
    """Preserve capture time and provenance. Return a validated profile row, never raw CLI."""
    q=check_demand(doc,query)
    cap=q['capability']
    resource=q['resource']
    selected=[b for b in doc['bindings'] if b['resource']==resource and b['capability']==cap]
    check(len(selected)==1)
    binding=selected[0]
    fields(envelope,'integration tool capture observed_ms query record','raw parser_version complete')
    check(envelope['query']==q and binding['integration']==envelope['integration']
          and binding['tool']==envelope['tool']=='pyats_run_show_command'
          and binding['adapter'] in ('archive','pyats'))
    capture=label(envelope['capture'])
    record=envelope['record']
    when=envelope['observed_ms']
    platform=doc['resources'][resource]['platform']
    packet,way,selectors=q['flow'],q['direction'],q['selectors']
    quality='complete'
    if platform=='asa':
        check('raw' not in envelope and 'parser_version' not in envelope)
        checked_response(record,resource,asa_command(cap,packet,way,selectors))
        try:
            fact=asa_read(record,cap,resource=resource,context=q['context'],flow=packet,direction=way,
                          selectors=selectors,complete=envelope.get('complete',False))
            if cap=='policy.acl' and not fact['effective']:
                quality='partial'
        except ObservationError as exc:
            if str(exc) not in ('truncated_output','ordered_nat_dependencies_required'):
                raise
            quality='truncated' if str(exc)=='truncated_output' else 'unavailable'
            fact={}
    else:
        check(platform=='iosxe' and cap=='route.lookup' and 'complete' not in envelope)
        dest=packet['destination' if way=='forward' else 'source']
        command='show ip route'+('' if q['vrf']=='default' else ' vrf '+q['vrf'])+' '+dest
        checked_response(record,resource,command)
        check(record.get('parsed') is True and record.get('capture_id')==capture)
        raw=envelope['raw']
        fields(raw,'capture_id device command output')
        check(raw['capture_id']==capture and raw['device']==resource and raw['command']==command)
        invocation=Invocation(digest([q,capture,when, binding['integration']])[:32],q['tenant'],resource,
                              'iosxe',command,when,envelope['parser_version'])
        ev=reconcile(invocation,record['output'],Capture(invocation,raw['output']),
                     now_ms=now_ms,max_age_ms=doc['limits']['age_ms'])
        if ev['quality'] in ('truncated','conflicting'):
            quality=ev['quality']
            fact={}
        else:
            fact=ios_route(dict(record,attempts_made=1,evidence=ev),tenant=q['tenant'],device=resource,
                           vrf=q['vrf'],address=dest,now_ms=now_ms,max_age_ms=doc['limits']['age_ms'])
            fact['reconciliation']='recovered' if ev['quality']=='recovered' else 'corroborated'
    item=dict(query=q,integration=binding['integration'],tool=binding['tool'],capture=capture,
              observed_ms=when,classification='operational',quality=quality,fact=fact)
    return observation(item,binding,q,now_ms,doc['limits']['age_ms'])
