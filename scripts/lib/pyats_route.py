"""Managed, single-read route lookup. The caller holds the inventory lock or an exclusive device lease."""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import time
import uuid

from protected_pyats import connection_policy, endpoint_identity
from reachability.route_evidence import Capture, Invocation, capture_problem, context, parse_command, reconcile


def _version():
    try:
        return importlib.metadata.version('genie.libs.parser')
    except importlib.metadata.PackageNotFoundError:
        return 'unknown'


def _guard(server, args, device, binding, mode):
    """Recheck the operator binding at the actual endpoint before any connection."""
    value = os.environ.get('NETCLAW_EVIDENCE_BINDING')
    if value is None:
        if mode=='asa_evidence':
            raise ValueError('requires_evidence_binding')
        return None
    from reachability.evidence_runtime import pyats_arguments, private
    obj = json.loads(value)
    q = obj['query']
    approval = obj['args']
    expected = pyats_arguments(q,device.os,args['timeout'])
    if (not server.collection.enabled or expected!=approval or expected!={**args,'output_mode':mode}
            or q['tenant']!=device.custom.get('tenant') or device.name!=q['resource']
            or (device.os=='asa' and (device.custom.get('context')!=q['context']
                                      or device.custom.get('vrf')!=q['vrf']))
            or binding.get('host_key_policy')!='strict' or binding['known_hosts_sha256']!=obj['known_hosts']
            or hashlib.sha256(private(server.TESTBED_PATH)).hexdigest()!=obj['testbed']):
        raise ValueError('evidence_binding_changed')
    return q


def lookup(server, args):
    """No parser retry, testbed fallback, caller-selected credentials or extra query."""
    name, command = args.get('device_name'), args.get('command')
    timeout, retries = args.get('timeout', 60), args.get('retries', 1)
    operation = uuid.uuid4().hex
    audit = 'refused'
    try:
        if (set(args) - {'device_name', 'command', 'timeout', 'retries'}
                or not isinstance(name, str) or not parse_command(command) or server.validate_show_command(command)
                or type(retries) is not int or retries != 1 or type(timeout) is not int or not 1 <= timeout <= 120):
            return {'status': 'error', 'code': 'invalid_route_arguments'}
        bounded = bool(getattr(getattr(server, 'collection', None), 'enabled', False))
        if (server._CONN_CACHE_TTL or server._dynamic_testbeds.active_entry() is not None
                or (not bounded and any(not job.done() for job in server.task_runtime.jobs.values()))):
            return {'status': 'error', 'code': 'requires_idle_uncached_static_testbed'}
        tb = server._load_testbed()
        device = tb.devices.get(name)
        if (device is None or device.os != 'iosxe' or device.name != name or device.is_connected()):
            return {'status': 'error', 'code': 'requires_fresh_iosxe_device'}
        binding = endpoint_identity(name, device)
        if binding.get('host_key_policy') != 'strict':
            return {'status': 'error', 'code': 'strict_host_key_required'}
        _guard(server, args, device, binding, 'route_evidence')
        tenant = device.custom.get('tenant')
        call = Invocation(operation, tenant, name, 'iosxe', command, time.time_ns() // 1000000, _version())
        if not context(call):
            return {'status': 'error', 'code': 'invalid_route_context'}
        # Preserve the configured SSH endpoint. Suppress init, reconnect and
        # diagnostic capture for this request only, as for other private reads.
        original_load = server._load_testbed
        original_args = server._get_testbed_connection_args
        options = {
            **connection_policy(), 'via': binding['connection'], 'log_stdout': False,
            'logfile': os.devnull, 'connection_timeout': timeout,
        }
        if not bounded:
            server._load_testbed = lambda: tb
            server._get_testbed_connection_args = lambda _: options
        actual = None
        audit = 'connection_failed'
        try:
            actual = (server._get_device(name, testbed=tb, connection_args=options)
                      if bounded else server._get_device(name))
            if actual is not device or actual.state_machine.current_state != 'enable':
                return {'status': 'error', 'code': 'initial_exec_state_required'}
            audit = 'outcome_unknown'
            raw = (server._read_cli(actual, command, timeout=timeout)
                   if bounded else actual.execute(command, timeout=timeout))
            audit = 'command_completed'
            parsed = None
            if not capture_problem(raw):
                try:
                    parsed = (server._parse_capture(actual, command, raw, allow_extra=False)
                              if bounded else actual.parse(command, output=raw))
                except Exception:
                    # A failed parser has no authority to issue another read.
                    pass
            evidence = reconcile(call, parsed, Capture(call, raw))
            audit = evidence['quality']
            return {'status': 'completed', 'device': name, 'command': command, 'parsed': isinstance(parsed, dict),
                    'attempts_made': 1, 'evidence': evidence}
        finally:
            try:
                server._disconnect_device(actual)
            finally:
                if not bounded:
                    server._load_testbed = original_load
                    server._get_testbed_connection_args = original_args
    except Exception:
        return {'status': 'error', 'code': 'route_lookup_' + audit, 'replay': False}
    finally:
        server._log_op('pyats_run_show_command', None, 'route_evidence ' + operation, audit)


def asa_lookup(server, args):
    """Bounded ASA reads only through a trusted evidence launcher. No raw output leaves this process."""
    from reachability.evidence_adapters import asa_read
    from reachability.evidence_contract import digest
    nonce = uuid.uuid4().hex
    outcome = 'refused'
    actual = None
    try:
        name, command, timeout = args['device_name'], args['command'], args['timeout']
        if (not server.collection.enabled or server._CONN_CACHE_TTL or server.validate_show_command(command)
                or server._dynamic_testbeds.active_entry() is not None or args['retries']!=1):
            return {'status':'error','code':'requires_bounded_static_testbed'}
        tb=server._load_testbed()
        device=tb.devices[name]
        if device.os!='asa' or device.name!=name or device.is_connected():
            return {'status':'error','code':'requires_fresh_asa_device'}
        binding=endpoint_identity(name,device)
        q=_guard(server,args,device,binding,'asa_evidence')
        options={**connection_policy(), 'via':binding['connection'], 'log_stdout':False,
                 'logfile':os.devnull,'connection_timeout':timeout}
        actual=server._get_device(name,testbed=tb,connection_args=options)
        if actual is not device or actual.state_machine.current_state!='enable':
            return {'status':'error','code':'initial_exec_state_required'}
        outcome='outcome_unknown'
        timestamp=time.time_ns()//1000000
        raw=server._read_cli(actual,command,timeout=timeout)
        outcome='invalid_observation'
        record=dict(status='completed',device=name,command=command,parsed=False,output=raw,attempts_made=1)
        fact=asa_read(record,q['capability'],resource=name,context=q['context'],flow=q['flow'],
                      direction=q['direction'],selectors=q['selectors'],complete=True)
        outcome='completed'
        return dict(status='completed',device=name,command=command,attempts_made=1,fact=fact,
                    observed_ms=timestamp,scope=digest(q),capture=nonce)
    except Exception:
        return {'status':'error','code':'asa_lookup_'+outcome,'replay':False}
    finally:
        try:
            if actual is not None:
                server._disconnect_device(actual)
        finally:
            server._log_op('pyats_run_show_command',None,'asa_evidence '+nonce,outcome)
