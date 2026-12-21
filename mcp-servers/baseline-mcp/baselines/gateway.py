"""Host-only transport for a registered workflow adapter. No general-purpose HTTP tool."""
from __future__ import annotations

from copy import deepcopy
import hashlib
from http.client import HTTPSConnection
import re
import ssl
import time

from .schema import (decode, digest, encode, fields, fingerprint, ident, integer, require,
                     resource_id, text)
from .workflow import Admission, Handoff, discover_schema


class Gateway:
    """One enrolled destination and workflow per instance.

    The trusted host resolves the certificate chain and credentials, reserves calls,
    rechecks authorization and supplies the current independently admitted proposal.
    The receiver must enforce these identities and deduplicate the operation itself.
    """

    def __init__(self,config,db,actor,*,authorize,credential,ca_pem,reserve,clock,admission,regenerate):
        conf=deepcopy(config)
        fields(conf,'host port tenant resource provider id version action certificate_sha256 timeout_ms')
        require(isinstance(conf['host'],str) and len(conf['host'])<=253
                and all(re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',name)
                        for name in conf['host'].split('.')),'invalid_gateway')
        integer(conf['port'],1,65535)
        integer(conf['timeout_ms'],50,30000)
        digest(conf['certificate_sha256'])
        text(resource_id(conf['resource']))
        for key in ('tenant','id','version','provider'):
            text(ident(conf[key]))
        require(conf['action'] in ('service_request','change_request','execute'),'unsupported_action')
        self._config=conf
        self.pin=fingerprint(conf)
        self._tls=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        if ca_pem is None:
            self._tls.load_default_certs()
        else:
            self._tls.load_verify_locations(cadata=ca_pem)
        self._tls.minimum_version=ssl.TLSVersion.TLSv1_2
        self._actor=text(ident(actor))
        self._reserve,self._authorize,self._credential=reserve,authorize,credential
        self._admission,self._regenerate=admission,regenerate
        self._handoff=Handoff(db,actor,self._permit,self._grant,self._proposal,self._submit,clock)

    def _permit(self,actor,action,tenant,resource,binding):
        cfg=self._config
        return (fingerprint(cfg)==self.pin and actor==self._actor and tenant==cfg['tenant']
                and resource==cfg['resource'] and action in ('discover','verify',cfg['action'])
                and self._authorize(actor,action,tenant,resource,binding,self.pin) is True)

    def _grant(self):
        grant=self._admission()
        require(isinstance(grant,Admission) and grant.gateway==self.pin
                and grant.action==self._config['action'],'wrong_registration')
        return grant

    def _proposal(self):
        value=self._regenerate()
        task=value.get('workflow')
        require(task and all(task.get(k)==self._config[k] for k in ('provider','id','version','action')),
                'proposal_changed')
        return value

    def _request(self,purpose,check,**values):
        cfg=self._config
        check()
        body={key:cfg[key] for key in ('provider','id','version','action','tenant','resource')}
        body.update(values,actor=self._actor,gateway=self.pin,purpose=purpose)
        payload=encode(body)
        require(len(payload)<=65536 and self._reserve(self.pin,purpose) is True,'budget_exhausted')
        check()
        started=time.monotonic()
        def remaining():
            seconds=cfg['timeout_ms']/1000-(time.monotonic()-started)
            require(seconds>0,'deadline_exceeded')
            return seconds
        conn=HTTPSConnection(cfg['host'],cfg['port'],context=self._tls,timeout=remaining())
        try:
            conn.connect()
            cert=conn.sock.getpeercert(binary_form=True)
            require(hashlib.sha256(cert).hexdigest()==cfg['certificate_sha256'],'identity_changed')
            check()
            token=self._credential(self.pin,purpose)
            require(isinstance(token,str) and re.fullmatch('[A-Za-z0-9._~+/-]{1,4096}={0,2}',token),
                    'credential_unavailable')
            check()
            conn.sock.settimeout(remaining())
            conn.request('POST','/v1/baseline-workflows/'+purpose,payload,
                         headers={'Content-Type':'application/json','Accept':'application/json',
                                  'Authorization':'Bearer '+token,'Connection':'close'})
            conn.sock.settimeout(remaining())
            with conn.getresponse() as response:
                lengths=response.headers.get_all('Content-Length',[])
                require(response.status==200 and len(lengths)==1 and re.fullmatch('[0-9]{1,5}',lengths[0])
                        and 0<int(lengths[0])<=65536 and not response.getheader('Transfer-Encoding')
                        and not response.getheader('Content-Encoding')
                        and response.headers.get_content_type()=='application/json','unexpected_reply')
                data=response.read(int(lengths[0]))
                require(len(data)==int(lengths[0]),'incomplete_reply')
                remaining()
                envelope=fields(decode(data,65536),'request result')
                require(envelope['request']==fingerprint(body),'reply_mismatch')
                return envelope['result']
        finally:
            conn.close()

    def discover(self):
        cfg=self._config
        def allowed(*_):
            return self._permit(self._actor,'discover',cfg['tenant'],cfg['resource'],None)
        def check():
            require(allowed(),'schema_denied')
        return discover_schema(cfg['provider'],cfg['id'],cfg['version'],allowed,
                               lambda *_:self._request('discover',check))

    def _submit(self,binding,inputs,operation):
        action=self._config['action']
        receipt=self.status(operation)
        require(receipt['state']=='unknown' and receipt['binding']==binding,'operation_spent')
        def check():
            grant,proposal=self._handoff._preflight(action)
            require(grant.operation==operation and grant.binding==binding and grant.change==receipt['change']
                    and grant.proposal==receipt['proposal'] and grant.approver==receipt['approver']
                    and encode(proposal['workflow']['inputs'])==encode(inputs),'approval_changed')
        return self._request(action,check,binding=binding,inputs=inputs,operation=operation,
                             proposal=receipt['proposal'],change=receipt['change'])

    def dispatch(self):
        return self._handoff.dispatch(self._config['action'])

    def status(self,operation):
        receipt=self._handoff.status(operation)
        require(receipt.get('gateway')==self.pin,'wrong_registration')
        return receipt

    def refresh(self,operation):
        previous=self.status(operation)
        def read(binding,external_id):
            def check():
                self._handoff._read_permit(previous)
                require(self.status(operation)==previous,'receipt_changed')
            return self._request('status',check,operation=operation,binding=binding,external_id=external_id)
        return self._handoff.refresh(operation,read)

    def verify(self,operation,proposal,readback):
        self.status(operation)
        return self._handoff.verify(operation,proposal,readback)
