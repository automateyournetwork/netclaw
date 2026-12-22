"""Compare a separate, successfully observed reference under the original profile and limits."""
from .adaptive import Walk, initial, selected_request
from .evidence_broker import Denied, require
from .evidence_contract import from_request
from .model import Clarification, Verdict


def _signature(cap,fact,packet):
    # Different source addresses alone say nothing about the fault.
    if cap in ('nat.rules','nat.translation','service.vip'):
        out=dict(fact)
        for field in ('translated','backend'):
            if field in out:
                out[field]={k:v for k,v in out[field].items() if v!=packet.get(k)}
        return out
    return fact


def _compare(subject,working):
    others={}
    for device,cap,direction,row in working.confirmed:
        others.setdefault((device,cap,direction),[]).append(row)
    earliest=True
    causes={eid for c in subject.result.root_causes for eid in c['evidence']}
    for device,cap,direction,left in subject.confirmed:
        options=others.get((device,cap,direction))
        if not options or cap in ('memory.reference','flow.observed','route.intent','inventory.discovery'):
            continue
        right=options.pop(0)
        if _signature(cap,left.fact,subject.packet)==_signature(cap,right.fact,working.packet):
            continue
        direct=left.id in causes
        subject.result.divergences.append(dict(capability=cap,device=device,direction=direction,
            subject=left.fact,reference=right.fact,evidence=[left.id,right.id],earliest_confirmed=direct and earliest,
            assessment='confirmed_decision' if direct else 'difference_only'))
        if direct:
            earliest=False


def compare_reference(subject,reference):
    result,broker=subject.result,subject.broker
    before=broker.budget.as_dict()
    try:
        if reference is None:
            hint=subject.ask(subject.entry,'memory.reference',subject.packet)
            reference=hint.fact.get('flow')
        other=selected_request(subject.doc,reference)
        packet=from_request(other)
        require(packet['source']!=subject.packet['source'] and all(packet.get(k)==subject.packet.get(k)
                for k in ('destination','destination_port','protocol')),'unsuitable_reference')
        # A remembered success alone cannot authorize or prove this flow.
        comparison=initial(other,broker)
        working=Walk(broker,packet,comparison,'reference')
        proof=working.ask(working.entry,'flow.observed',packet)
        require(proof and proof.fact['outcome']=='success','reference_unverified')
        require(working.run()==Verdict.ALLOWED and working.observed_success,'reference_unverified')
        result.references.append(dict(flow=packet,verdict='ALLOWED',scope='observed-communication',
                                      evidence=[proof.id],paths=[p.id for p in comparison.paths]))
        result.targeting['assessment']['working_reference_verified']=True
        result.targeting['facts'].extend(comparison.targeting['facts'])
        result.evidence.extend(comparison.evidence)
        result.paths.extend(comparison.paths)
        result.integrations.extend(x for x in comparison.integrations if x not in result.integrations)
        _compare(subject,working)
    except (Denied,ValueError,TypeError,AttributeError,Clarification):
        subject.gap(subject.entry,'memory.reference',subject.packet,'independent_working_reference_required')
    finally:
        after=broker.budget.as_dict()
        result.reference_budget={key:after[key]-before[key] for key in
                                 ('commands','device_queries','tool_calls','model_calls','retries')}
