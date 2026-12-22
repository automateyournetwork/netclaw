"""Demand-driven reachability. Every decision names the exact observations on which it depends."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import ipaddress

from .evidence_broker import Denied, require
from .evidence_contract import demand, digest, from_request, label, ObservationError
from .model import AnalysisResult, Evidence, EvidenceClass, Hop, Path, Scope, Verdict, estimate_tokens, normalize

CURRENT = ('operational','configuration')
MAX_HOPS = 32


def selected_request(doc, raw):
    """Missing context may only come from the one explicitly selected profile."""
    require(isinstance(raw,dict) and set(raw)<={
        'source','destination','protocol','port','destination_port','source_port','tenant','vrf',
        'source_device','security_context','application'}, 'request_shape')
    require(not ('port' in raw and 'destination_port' in raw),'conflicting_port')
    resource = doc['entry']
    for k,v in (('tenant',doc['tenant']),('vrf',doc['vrf']),('source_device',resource),
                ('security_context',doc['resources'][resource]['context'])):
        require(raw.get(k,v)==v,'context_denied')
    if raw.get('application') is not None:
        label(raw['application'])
    request = normalize(dict(raw,tenant=doc['tenant'],vrf=doc['vrf'],source_device=resource,
                             security_context=doc['resources'][resource]['context']))
    require(from_request(request) in doc['flows'],'flow_denied')
    return request


@dataclass(frozen=True)
class Read:
    id: str
    fact: dict
    current: bool
    operational: bool
    sufficient: bool

    def __bool__(self):
        return self.sufficient


NONE = Read('',{},False,False,False)


def ids(*observations):
    return list(dict.fromkeys(o.id for o in observations if o.id))


@dataclass
class Boundary:
    device: str
    original: dict
    emitted: dict
    ingress: str | None
    egress: str | None = None
    route: Read = NONE
    decision: Read = NONE
    nat: Read = NONE
    xlate: Read = NONE
    certain: bool = True
    back: Read = NONE
    certain_before_vpn: bool = False
    reverse_decision: Read = NONE


class Walk:
    def __init__(self, broker, packet, result, name='subject'):
        self.broker=broker
        self.doc=broker.doc
        self.packet=packet
        self.result=result
        self.name=name
        self.entry=self.doc['entry']
        self.data=result.targeting
        self.assessment=self.data['assessment']
        self.forward=Path(name+'-forward','forward',[],Verdict.INDETERMINATE,'forward coverage incomplete')
        self.reverse=Path(name+'-return','return',[],Verdict.INDETERMINATE,'return coverage incomplete')
        result.paths.extend([self.forward,self.reverse])
        self.reads={}
        self.confirmed=[]
        self.chain=[]
        self.observed=NONE
        self.observed_success=False
        self.backend=None
        self.blocked=False
        self.path_ok=True

    def gap(self,device,cap,packet,reason,direction='forward',selectors=None,**extra):
        row=dict(resource=device,capability=cap,direction=direction,flow=packet,
                 selectors=selectors or {},reason=reason,**extra)
        if row not in self.data['demands']:
            self.data['demands'].append(row)
        problem=f'{device} {direction} {cap} ({reason})'
        if problem not in self.result.limitations:
            self.result.limitations.append(problem)

    def ask(self,device,cap,packet,way='forward',selectors=None,*,classes=('operational',),optional=False):
        if optional and not self.broker.supports(device,cap):
            return NONE
        try:
            q=demand(self.doc,device,cap,packet,way,selectors)
            key=digest(q)
            if key in self.reads:
                return self.reads[key]
            item=self.broker.request(q)
        except (Denied,ObservationError) as error:
            reason=str(error)
            self.gap(device,cap,packet,reason,way,selectors)
            if reason in ('conflicting_observations','conflicting_capture'):
                self.conflict(device,cap,[])
            return NONE
        # Discovery and remembered identities require a new decision before their release.
        fact=item['fact']
        shown=deepcopy(fact)
        if cap=='inventory.discovery':
            shown.pop('owner',None)
            shown.pop('context',None)
        elif cap=='memory.reference':
            shown={}
        elif cap=='service.vip' and shown.get('backend') not in self.doc['flows']:
            shown.pop('backend',None)
        elif cap in ('nat.rules','nat.translation') and shown.get('translated') not in self.doc['flows']:
            shown.pop('translated',None)
        eid='obs-'+digest([self.name,item])[:18]
        cls,quality=item['classification'],item['quality']
        present=quality in ('complete','partial')
        usable=quality=='complete' and cls in classes
        ev=Evidence(eid,EvidenceClass(cls),device,item['integration'],cap,
                    f"{way} {cap} ({quality})",item['observed_ms'],self.broker.clock(),
                    platform=self.doc['resources'][device]['platform'],vrf=q['vrf'],tenant=q['tenant'],
                    rule=shown.get('rule'),route=shown.get('prefix'),confidence='high' if usable else 'limited')
        self.result.add_evidence(ev)
        if item['integration'] not in self.result.integrations:
            self.result.integrations.append(item['integration'])
        self.data['facts'].append(dict(id=eid,query=q,quality=quality,capture=item['capture'],fact=shown,
                                       tool=item['tool'],integration=item['integration'],classification=cls,
                                       observed_ms=item['observed_ms'],usable=usable))
        read=Read(eid,fact,present and cls in CURRENT,quality=='complete' and cls=='operational',usable)
        self.reads[key]=read
        if usable and fact==shown:
            self.confirmed.append((device,cap,way,read))
        elif not usable and cap not in ('memory.reference','memory.vpn'):
            self.gap(device,cap,packet,'requires_current_evidence' if quality=='complete' else quality,way,selectors)
        return read

    def conflict(self,device,cap,evidence):
        self.result.conflicts.append(dict(device=device,capability=cap,kind=cap,evidence=evidence,
                                          explanation='Resolve current evidence differences before acting.',
                                          statement='Current facts disagree. Resolve the difference before acting.'))

    def stop(self,at,category,statement,proof,*,rule=None,way='forward',action=None,details=None):
        """Do not turn a possible downstream decision into a proven failure."""
        reason=dict(device=at.device,vrf=self.doc['vrf'],context=self.doc['resources'][at.device]['context'],
                    path=self.name+'-'+way,category=category,statement=statement,rule=rule,evidence=proof)
        if not self.path_ok:
            self.result.hypotheses.append({**reason,'needs':'confirmed path to the decision point'})
            return
        self.blocked=True
        self.result.root_causes.append(reason)
        if action:
            self.result.remediation.append(dict(kind='advisory',category=category,advisory_only=True,
                requires_review=True,device=at.device,vrf=self.doc['vrf'],context=reason['context'],action=action,
                flow=at.original,evidence=proof,rule=rule,**(details or {})))

    def security(self,at,way):
        controls=self.doc['resources'][at.device]['controls']
        current=at.original
        if 'policy' in controls and way=='forward':
            binding=self.ask(at.device,'policy.binding',current,selectors={'interface':at.ingress},classes=CURRENT)
            if binding:
                rule=self.ask(at.device,'policy.acl',current,selectors=binding.fact,classes=CURRENT)
                if rule.current:
                    decision=rule.fact['decision']
                    if at.device==self.entry or self.assessment['local_ingress_policy']=='unknown':
                        self.assessment['local_ingress_policy']=decision.upper()
                    self.forward.policy.append(dict(device=at.device,rule=rule.fact['rule'],decision=decision,
                                                effective=bool(rule and rule.fact['effective']),evidence=ids(binding,rule)))
                    if rule and rule.fact['effective'] and decision=='deny':
                        self.stop(at,'acl','An effective ingress rule denies the requested tuple.',ids(binding,rule),
                                  rule=rule.fact['rule'],action='Review the intended ingress exception for this exact '
                                  'tuple against the cited rule, object membership and higher-priority security policy.')
                        return
                if not rule or not rule.fact['effective'] or rule.fact['decision']!='permit':
                    at.certain=False
                    self.gap(at.device,'policy.acl',current,'effective_order_required',selectors=binding.fact)
            else:
                at.certain=False
        for control,cap,target in (
                ('identity','identity.session',self.result.identity),('fabric','fabric.contract',self.result.fabric),
                ('deployment','policy.deployment',self.result.policy_deployment),
                ('policy','state.return',self.reverse.policy)):
            if control not in controls or (cap=='state.return' and way!='return'):
                continue
            read=self.ask(at.device,cap,current,way)
            if read:
                target.append(dict(device=at.device,direction=way,evidence=ids(read),**read.fact))
                if read.fact['effective'] and read.fact['decision']=='deny':
                    self.stop(at,cap,'A current effective decision denies the flow.',ids(read),way=way,
                              rule=read.fact['rule'],action='Review the cited effective decision for the exact '
                              'identity and tuple. Check the deployed policy before planning a change.')
                    return
            if not read or not read.fact['effective'] or read.fact['decision']!='permit':
                at.certain=False

    def route(self,at,packet,way):
        device=at.device
        route=self.ask(device,'route.lookup',packet,way)
        fib=self.ask(device,'forwarding.decision',packet,way)
        if way=='forward':
            at.route,at.decision=route,fib
        else:
            at.back,at.reverse_decision=route,fib
        if not route:
            at.certain=False
            return None
        r=route.fact
        if r.get('reconciliation')=='recovered' and way=='forward':
            self.assessment['forward_route_recovered']=True
        if r['disposition']=='tunnel' and way=='return':
            self.assessment['return_vti_route_observed']=True
        if r['disposition'] in ('missing','drop'):
            if (way=='forward' and 'nat' in self.doc['resources'][device]['controls']
                    and not at.nat):
                # A pre-translation miss does not exclude a different routed destination.
                self.gap(device,'nat.rules',packet,'pre_route_translation_unresolved')
            elif fib and fib.fact['action']=='drop':
                intent=self.ask(device,'route.intent',packet,way,classes=CURRENT,optional=True)
                advice=None
                if intent:
                    advice='Review the intended route and its next-hop dependency in the cited VRF. Validate ' \
                           'policy routing, recursion, loop prevention and reverse reachability first.'
                self.stop(at,'routing','The route lookup and forwarding decision confirm a local discard.',
                          ids(route,fib,intent),way=way,action=advice,details=intent.fact)
            elif fib and fib.fact['action']!='unknown':
                self.conflict(device,'route.lookup',ids(route,fib))
            at.certain=False
            return None
        if len(r['paths'])!=1:
            at.certain=False
            self.gap(device,'forwarding.decision',packet,'multiple_candidates',way)
            return None
        path=r['paths'][0]
        if not fib or fib.fact['action']=='unknown':
            at.certain=False
            if fib:
                self.gap(device,'forwarding.decision',packet,'forwarding_unverified',way)
        else:
            expected='deliver' if r['disposition']=='connected' else 'forward'
            if fib.fact!=dict(path,action=expected):
                at.certain=False
                self.conflict(device,'forwarding.decision',ids(route,fib))
                return None
        return path

    def translate(self,at):
        sel={'ingress':at.ingress,'egress':at.egress}
        rule=at.nat=self.ask(at.device,'nat.rules',at.original,selectors=sel,classes=CURRENT)
        xlate=at.xlate=self.ask(at.device,'nat.translation',at.original,selectors=sel)
        if not rule or not xlate or not rule.fact['ordered']:
            at.certain=False
            self.gap(at.device,'route.lookup',at.original,'requires_translated_tuple',requires='nat.rules')
            return False
        packet=rule.fact['translated']
        if packet!=xlate.fact['translated']:
            self.conflict(at.device,'nat.translation',ids(rule,xlate))
            at.certain=False
            return False
        if packet not in self.doc['flows']:
            self.gap(at.device,'route.lookup',at.original,'translated_flow_denied')
            at.certain=False
            return False
        if packet!=at.original:
            path=self.route(at,packet,'forward')
            if not path or path['interface']!=at.egress:
                self.gap(at.device,'nat.rules',at.original,'translated_egress_unresolved',selectors=sel)
                at.certain=False
                return False
        at.emitted=packet
        self.assessment['effective_nat']=rule.fact['action']
        self.result.transformations.append(dict(device=at.device,original=at.original,translated=packet,
            action=rule.fact['action'],rule=rule.fact['rule'],reverse=xlate.fact['reverse'],evidence=ids(rule,xlate)))
        if not xlate.fact['reverse']:
            at.certain=False
            self.gap(at.device,'nat.translation',at.original,'reverse_mapping_unverified','return',sel)
        return True

    def owner(self,at,path,packet,way):
        sel=dict(ip=path['next_hop'],interface=path['interface'])
        local=self.ask(at.device,'neighbor.owner',packet,way,sel)
        inventory=self.ask(at.device,'inventory.discovery',packet,way,sel,classes=CURRENT)
        key=lambda cap:self.broker.bindings[(at.device,cap)]['integration']
        if not (local and inventory and key('neighbor.owner')!=key('inventory.discovery')
                and all(inventory.fact[k]==v for k,v in local.fact.items())):
            self.gap(at.device,'inventory.discovery',packet,'independent_owner_evidence_required',way,sel)
            return None
        target=inventory.fact['owner']
        candidates=[name for name,resource in self.doc['resources'].items() if sel['ip'] in resource.get('addresses',[])]
        ha=inventory.fact['ha']
        if (target not in candidates or self.doc['resources'][target]['context']!=inventory.fact['context']
                or ha not in ('active','standalone') or (ha=='standalone' and len(candidates)!=1)):
            self.gap(at.device,'inventory.discovery',packet,'ambiguous_owner',way,sel)
            return None
        try:
            self.broker.admit(demand(self.doc,target,'route.lookup',packet,way))
        except Denied:
            self.gap(at.device,'inventory.discovery',packet,'new_resource_authorization_required',way,sel)
            return None
        self.result.ha.append(dict(device=target,context=inventory.fact['context'],ha=ha,direction=way,
                                   evidence=ids(local,inventory)))
        return target

    def vpn(self,at,way,interface,route_based):
        packet=at.emitted if way=='forward' else at.original
        selectors={'interface':interface}
        hint=self.ask(at.device,'memory.vpn',packet,way,optional=True)
        binding=self.ask(at.device,'vpn.binding',packet,way,selectors,classes=CURRENT)
        if not binding:
            at.certain=False
            if hint.fact or route_based:
                self.result.vpn.append(dict(device=at.device,direction=way,status='candidate',
                    tunnel=hint.fact.get('tunnel',interface),remote=hint.fact.get('remote'),
                    evidence=ids(hint,at.route if way=='forward' else at.back)))
            self.gap(at.device,'vpn.selectors',packet,'requires_current_tunnel',way,requires='vpn.binding')
            return
        link=binding.fact
        if route_based and (link['mode']!='route' or link['tunnel']!=interface):
            at.certain=False
            self.conflict(at.device,'vpn.binding',ids(binding,at.route if way=='forward' else at.back))
            return
        self.assessment['vpn_binding']='verified'
        selector={'tunnel':link['tunnel']}
        rules=self.ask(at.device,'vpn.selectors',packet,way,selector,classes=CURRENT)
        state=self.ask(at.device,'vpn.state',packet,way,selector)
        record=dict(device=at.device,direction=way,status='bound',**link,
                    state=state.fact['state'] if state else 'unknown',
                    remote_visible=bool(state and state.fact['remote_visible']),evidence=ids(binding,rules,state))
        self.result.vpn.append(record)
        if rules:
            local=ipaddress.ip_network(rules.fact['local'])
            remote=ipaddress.ip_network(rules.fact['remote'])
            def applies(p):
                src,dst=(p['source'],p['destination']) if way=='forward' else (p['destination'],p['source'])
                return ipaddress.ip_address(src) in local and ipaddress.ip_address(dst) in remote
            record['selector_match']=applies(packet)
            if not record['selector_match']:
                at.certain=False
                if (way=='forward' and at.nat and at.xlate and at.nat.fact['ordered']
                        and at.emitted!=at.original and applies(at.original) and at.certain_before_vpn):
                    self.stop(at,'nat-vpn','The ordered translation changes a matching flow to one outside '
                              'the applicable VPN selectors.',ids(at.nat,at.xlate,binding,rules,at.route,at.decision),
                              rule=at.nat.fact['rule'],
                              action='Review a scoped NAT exemption or the intended VPN selectors with both '
                              'tunnel owners. Check rule precedence and reverse selectors before approval.')
                else:
                    self.gap(at.device,'vpn.selectors',packet,'selector_mismatch',way,selector)
        if not rules or not state or state.fact['state']!='established':
            at.certain=False
            self.gap(at.device,'vpn.state',packet,'tunnel_not_verified',way,selector)
        if not record['remote_visible'] or route_based:
            # Even an operational VTI has no next-hop identity by itself.
            at.certain=False
            self.gap(at.device,'route.lookup',packet,'remote_segment_unobserved',way)

    def service(self,at):
        vip=self.ask(at.device,'service.vip',at.original)
        if not vip:
            at.certain=False
            return
        self.result.legs.append(dict(leg='client-to-vip',device=at.device,virtual=vip.fact['vip'],
                                status='ALLOWED' if at.certain else 'INDETERMINATE',evidence=ids(vip)))
        if not vip.fact['healthy']:
            self.stop(at,'service','The observed service has no healthy selected backend.',ids(vip),
                      action='Verify the service health check, pool membership and backend route before any change.')
            return
        backend=vip.fact['backend']
        if backend not in self.doc['flows'] or self.name.endswith('-backend'):
            at.certain=False
            self.gap(at.device,'service.vip',at.original,'backend_flow_denied')
            return
        self.backend=(at.device,backend,vip)

    def outward(self):
        device,packet=self.entry,self.packet
        for _ in range(MAX_HOPS):
            if any(b.device==device for b in self.chain):
                self.gap(device,'route.lookup',packet,'forwarding_loop')
                return
            resource=self.doc['resources'][device]
            if resource['platform'] in ('asa','ftd'):
                self.assessment['firewall_target']=device
            at=Boundary(device,packet,packet,resource.get('ingress'))
            self.chain.append(at)
            hop=Hop(device,self.doc['vrf'],'unknown','Local coverage incomplete',packet={'in':packet})
            self.forward.hops.append(hop)
            self.security(at,'forward')
            if self.blocked:
                hop.decision='drop'
                hop.evidence=self.result.root_causes[-1]['evidence']
                return
            path=self.route(at,packet,'forward')
            hop.evidence=ids(at.route,at.decision)
            if not path:
                if self.blocked:
                    hop.decision='drop'
                self.path_ok=False
                return
            at.egress=hop.egress=path['interface']
            hop.next_hop=path['next_hop']
            controls=resource['controls']
            nat_known='nat' not in controls or self.translate(at)
            if nat_known:
                hop.packet['out']=at.emitted
                if at.emitted!=packet and at.route and at.route.fact['paths']:
                    path=at.route.fact['paths'][0]
                    hop.next_hop=path['next_hop']
            hop.evidence=list(dict.fromkeys(hop.evidence+ids(at.nat,at.xlate,at.route,at.decision)))
            tunnel=at.route.fact.get('disposition')=='tunnel'
            if 'vpn' in controls or tunnel:
                at.certain_before_vpn=at.certain
                if nat_known:
                    self.vpn(at,'forward',at.egress,tunnel)
                else:
                    hint=self.ask(device,'memory.vpn',packet,optional=True)
                    if hint.fact:
                        self.result.vpn.append(dict(device=device,status='candidate',direction='forward',
                                                   evidence=ids(hint),**hint.fact))
                    self.gap(device,'vpn.selectors',packet,'requires_current_tunnel',requires='vpn.binding')
            if self.blocked:
                hop.decision='drop'
                return
            if at.route.fact.get('disposition')=='connected':
                if 'service' in controls and not (self.name.endswith('-backend') and device==self.entry):
                    if self.path_ok and at.certain and nat_known:
                        self.service(at)
                    else:
                        self.gap(device,'service.vip',packet,'client_delivery_unverified')
                self.path_ok &= at.certain
                if self.blocked:
                    hop.decision='drop'
                elif self.path_ok:
                    hop.decision='deliver'
                    hop.detail='Delivery supported by the observed forwarding decision'
                    self.forward.status=Verdict.ALLOWED
                    self.forward.reason=hop.detail
                return
            self.path_ok &= at.certain
            if at.certain:
                hop.decision='forward'
                hop.detail='Forwarding decision verified to the next boundary'
            if not nat_known or not path['next_hop']:
                return
            owner=self.owner(at,path,at.emitted,'forward')
            if not owner or not self.path_ok:
                return
            device,packet=owner,at.emitted
        self.gap(device,'route.lookup',packet,'path_depth_limit')

    def inward(self):
        covered=self.forward.status==Verdict.ALLOWED
        for idx in reversed(range(len(self.chain))):
            at=self.chain[idx]
            resource=self.doc['resources'][at.device]
            # An isolated return lookup remains useful when ownership is unresolved.
            certain=at.certain
            at.certain=True
            if covered:
                self.security(at,'return')
            if self.blocked:
                self.reverse.hops.append(Hop(at.device,self.doc['vrf'],'drop','Return policy denied',
                                             self.result.root_causes[-1]['evidence']))
                return
            before=NONE
            if at.emitted!=at.original:
                before=self.ask(at.device,'route.lookup',at.emitted,'return')
                if not before:
                    at.certain=False
            path=self.route(at,at.original,'return')
            hop=Hop(at.device,self.doc['vrf'],'unknown','Return coverage incomplete',ids(at.back,at.reverse_decision,before),
                    packet={'in':at.emitted,'out':at.original})
            self.reverse.hops.append(hop)
            if not path:
                if self.blocked:
                    hop.decision='drop'
                return
            hop.egress,hop.next_hop=path['interface'],path['next_hop']
            tunnel=at.back.fact['disposition']=='tunnel'
            if tunnel and not covered:
                self.result.vpn.append(dict(device=at.device,direction='return',status='candidate',
                                           tunnel=hop.egress,remote=at.back.fact['prefix'],evidence=ids(at.back)))
            elif covered and (tunnel or ('vpn' in resource['controls'] and hop.egress!=at.ingress)):
                self.vpn(at,'return',hop.egress,tunnel)
            if covered and 'policy' in resource['controls'] and hop.egress!=at.ingress:
                at.certain=False
                self.gap(at.device,'state.return',at.original,'asymmetric_state_dependency','return')
            if not covered or not certain or not at.certain:
                return
            if idx:
                if not hop.next_hop or self.owner(at,path,at.original,'return')!=self.chain[idx-1].device:
                    self.gap(at.device,'inventory.discovery',at.original,'asymmetric_return_unverified','return')
                    return
                hop.decision='forward'
                hop.detail='Return ownership and forwarding corroborated'
            elif at.back.fact['disposition']=='connected':
                hop.decision='deliver'
                hop.detail='Return delivery supported by current evidence'
                self.reverse.status=Verdict.ALLOWED
                self.reverse.reason=hop.detail
                self.assessment['whole_return_path']='verified'
            else:
                self.gap(at.device,'route.lookup',at.original,'return_boundary_unresolved','return')

    def run(self):
        self.observed=self.ask(self.entry,'flow.observed',self.packet,optional=True)
        self.observed_success=bool(self.observed and self.observed.fact['outcome']=='success')
        self.outward()
        if not self.blocked:
            self.path_ok=self.forward.status==Verdict.ALLOWED
            self.inward()
        if self.blocked:
            cause=self.result.root_causes[-1]
            path=self.reverse if cause['path']==self.reverse.id else self.forward
            path.status,path.reason=Verdict.BLOCKED,cause['statement']
        allowed=self.forward.status==self.reverse.status==Verdict.ALLOWED
        if allowed and self.backend:
            device,packet,vip=self.backend
            back=Walk(self.broker,packet,self.result,self.name+'-backend')
            back.entry=device
            outcome=back.run()
            self.confirmed.extend(back.confirmed)
            self.result.legs.append(dict(leg='vip-to-backend',device=device,member=packet['destination'],
                                        status=outcome.value,evidence=ids(vip)))
            self.blocked=outcome==Verdict.BLOCKED
            allowed=outcome==Verdict.ALLOWED
        if (self.blocked and self.observed_success) or (allowed and self.observed and self.observed.fact['outcome']=='failure'):
            self.conflict(self.entry,'flow.observed',ids(self.observed))
        if self.result.conflicts:
            self.result.hypotheses.extend({**c,'needs':'resolve conflicting evidence'} for c in self.result.root_causes)
            self.result.remediation.clear()
            self.result.root_causes.clear()
            return Verdict.INDETERMINATE
        if self.blocked:
            return Verdict.BLOCKED
        return Verdict.ALLOWED if allowed else Verdict.INDETERMINATE


def initial(request,broker):
    result=AnalysisResult(request,'evidence-'+broker.doc['mode'],budget=broker.budget,created_ms=broker.clock())
    result.targeting=dict(profile=broker.doc['id'],facts=[],demands=[],last_verified={},
        assessment=dict(complete_rib=False,forward_route_recovered=False,forwarding_verified=False,
            second_device_read_for_parser_recovery=False,return_vti_route_observed=False,
            local_ingress_policy='unknown',effective_nat='unknown',vpn_binding='unverified',
            whole_return_path='unverified',working_reference_verified=False,firewall_target=None))
    return result


def investigate(broker,raw,*,reference=None,compare=False):
    request=selected_request(broker.doc,raw)
    result=initial(request,broker)
    walk=Walk(broker,from_request(request),result)
    result.verdict=walk.run()
    detail=result.targeting
    for path in result.paths:
        last=next((h for h in reversed(path.hops) if h.evidence),None)
        if last:
            detail['last_verified'][path.id]=dict(resource=last.device,evidence=last.evidence,
                                                 decision=last.decision)
    detail['assessment']['forwarding_verified']=result.verdict==Verdict.ALLOWED
    if walk.observed_success and result.verdict==Verdict.ALLOWED:
        result.scope=Scope.OBSERVED
    elif any(e.classification==EvidenceClass.OPERATIONAL for e in result.evidence):
        result.scope=Scope.OPERATIONAL
    if reference is not None or compare:
        from .adaptive_reference import compare_reference
        compare_reference(walk,reference)
    elif result.verdict!=Verdict.ALLOWED:
        walk.gap(walk.entry,'memory.reference',walk.packet,'independent_working_reference_required')
    detail['accounting']=dict(broker.stats)
    result.explanation={
        Verdict.BLOCKED:result.root_causes[0]['statement'] if result.root_causes else 'Confirmed local denial.',
        Verdict.ALLOWED:'The observed decisions support forward and return delivery within the reviewed scope.',
        Verdict.INDETERMINATE:'Path evidence is incomplete or conflicting. No end-to-end conclusion is justified.',
    }[result.verdict]
    result._broker=broker
    broker.verify_disclosure()
    return result


def project(result):
    """One disclosure path for CLI, MCP and named HUD. No detached evidence or uncited verdicts."""
    broker=result._broker
    broker.verify_disclosure()
    out=result.as_dict(max_age_ms=broker.age,now_ms=broker.clock())
    limit=result.budget.max_result_tokens
    if estimate_tokens(out)>limit:
        out=dict(id=result.id,mode=result.mode,verdict='INDETERMINATE',verdict_scope='configuration-derived',
                 explanation='Evidence exceeds the approved response budget. Narrow this investigation.',
                 truncated={'max_result_tokens':limit},limitations=['result_token_budget'])
    require(estimate_tokens(out)<=limit,'result_token_budget')
    broker.verify_disclosure()
    return out
