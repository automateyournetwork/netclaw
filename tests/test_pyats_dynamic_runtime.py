"""Actual pinned MCP/pyATS acceptance. Opt in with PYATS_TEST_RUNTIME/UPSTREAM.

Synthetic RFC5737/RFC3849 inventory only. Never probes, logs in or runs commands.
"""
import asyncio
from datetime import datetime, timezone
import importlib.util
import functools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import time
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[1]
RUNTIME=os.environ.get('PYATS_TEST_RUNTIME')
UPSTREAM=os.environ.get('PYATS_TEST_UPSTREAM')


def fixture(kind='structured',name=None):
    value=json.loads((ROOT/f'tests/fixtures/pyats-testbeds/{kind}.json').read_text())
    stamp=datetime.now(timezone.utc).isoformat()
    for source in value['sources']:
        source['capturedAt']=stamp
        if 'snapshotCapturedAt' in source:source['snapshotCapturedAt']=stamp
        for endpoint in source.get('endpoints',{}).values():endpoint['observedAt']=stamp
    if name:value['name']=name
    return value


def native_case(fn):
    @functools.wraps(fn)
    async def wrapped(self):
        async with self.client:
            return await fn(self)
    return wrapped


@unittest.skipUnless(RUNTIME and UPSTREAM,'Set isolated PYATS_TEST_RUNTIME and PYATS_TEST_UPSTREAM for actual MCP acceptance')
class NativeDynamicTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from mcp.client.client import Client
        from mcp.client.stdio import StdioServerParameters,stdio_client
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.private=Path(self.temp.name).resolve();self.errors=tempfile.TemporaryFile(mode='w+');self.addCleanup(self.errors.close)
        ids=[p.stem for p in (ROOT/'tests/fixtures/pyats-testbeds').glob('*.json')]
        static=self.private/'operator.yaml';static.write_text('devices: {}\n')
        self.env={'PATH':os.environ['PATH'],'PYATS_VENV':RUNTIME,'PYATS_UPSTREAM_SCRIPT':UPSTREAM,
            'NETCLAW_TESTBED_MODE':'dynamic','NETCLAW_TESTBED_SOURCES':','.join(ids),
            'PYATS_TESTBED_PATH':str(static),'PYATS_MCP_ARTIFACTS_DIR':str(self.private/'artifacts'),
            'NETCLAW_USERNAME':'synthetic-user','NETCLAW_PASSWORD':'SYNTHETIC-NOT-A-REAL-PASSWORD',
            'NETCLAW_ENABLE_PASSWORD':'SYNTHETIC-NOT-A-REAL-ENABLE','PYTHON_DOTENV_DISABLED':'1',
            'NETCLAW_RUNTIME_ENV':str(self.private/'selected.env'),'NETCLAW_RUNTIME_ROOT':str(self.private/'python-runtimes')}
        self.env['NETCLAW_CHANGE_ROOT']=str(self.private/'netclaw-changes')
        self.params=StdioServerParameters(command=sys.executable,args=[str(ROOT/'scripts/pyats-stdio.py')],env=self.env,cwd=self.private)
        self.client=Client(stdio_client(self.params,errlog=self.errors),read_timeout_seconds=60)


    async def call(self,name,args=None,client=None):
        response=await (client or self.client).call_tool(name,args or {})
        self.assertFalse(response.is_error)
        return json.loads(''.join(b.text for b in response.content if b.type=='text'))

    async def test_explicit_session_survives_clients_and_rejects_unauthenticated_access(self):
        from mcp.client.client import Client
        from mcp.client.stdio import StdioServerParameters,stdio_client
        descriptor=self.private/'persistent.json'
        # Settings for a standalone upstream service must never configure the
        # managed listener or supply an alternative bearer for this session.
        inherited = {**self.env, 'PYATS_MCP_HTTP_HOST':'0.0.0.0', 'PYATS_MCP_HTTP_TOKEN':'unrelated'}
        owner=subprocess.Popen([sys.executable,str(ROOT/'scripts/pyats-stdio.py'),'--serve-session',str(descriptor)],
                               env=inherited,stdout=self.errors,stderr=self.errors)
        try:
            deadline=time.monotonic()+45
            while not descriptor.exists():
                self.assertIsNone(owner.poll(),'Persistent owner failed')
                if time.monotonic()>deadline:self.fail('Session startup timed out')
                await asyncio.sleep(.1)
            state=json.loads(descriptor.read_text())
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for headers in ({}, {'Authorization': 'Bearer unrelated'}):
                request = urllib.request.Request(f"http://127.0.0.1:{state['port']}/mcp", headers=headers)
                with self.assertRaises(urllib.error.HTTPError) as error:
                    opener.open(request,timeout=5)
                self.assertEqual(error.exception.code,401)
            params=StdioServerParameters(command=sys.executable,args=[str(ROOT/'scripts/pyats-stdio.py')],
                                        env={**self.env,'PYATS_SESSION_FILE':str(descriptor)},cwd=self.private)
            async with Client(stdio_client(params,errlog=self.errors),read_timeout_seconds=60) as first:
                self.assertEqual(len((await first.list_tools()).tools),35)
                candidate=fixture(name='across-turns')
                self.assertEqual((await self.call('netclaw_testbed_compose',{'envelope':candidate},first))['status'],'completed')
                self.assertEqual((await self.call('pyats_testbed_validate',{'name':'across-turns'},first))['status'],'completed')
                self.assertEqual((await self.call('pyats_testbed_activate',{'name':'across-turns'},first))['active'],'across-turns')
                original=await self.call('pyats_list_devices',client=first)
            async with Client(stdio_client(params,errlog=self.errors),read_timeout_seconds=60) as second:
                current=await self.call('pyats_list_devices',client=second)
                self.assertEqual(current['privateMigration'],original['privateMigration'])
                self.assertEqual((await self.call('pyats_testbed_list',client=second))['active'],'across-turns')
            owner.terminate();owner.wait(timeout=10)
            # Stale descriptors cannot recreate the process or inventory.
            failed=subprocess.run([sys.executable,str(ROOT/'scripts/pyats-stdio.py')],env=params.env,
                                  input='',capture_output=True,text=True,timeout=10)
            self.assertNotEqual(failed.returncode,0)
            self.assertNotIn(state['token'],failed.stdout+failed.stderr)
        finally:
            if owner.poll() is None:owner.terminate();owner.wait(timeout=10)

    @native_case
    async def test_all_sources_actual_builder_schema_activation_and_guards(self):
        tools=(await self.client.list_tools()).tools
        self.assertEqual(len(tools),35)
        config=next(t for t in tools if t.name=='pyats_configure_device')
        self.assertIn('artifact_ref',config.input_schema['properties'])
        self.assertIn('grant_ref',config.input_schema['properties'])
        self.assertNotIn('config_commands',config.input_schema.get('required',[]))
        self.assertFalse(any('approve' in t.name or 'grant' in t.name for t in tools))
        self.assertEqual(len([t for t in tools if t.name.startswith('pyats_testbed_')]),8)
        self.assertEqual((await self.call('pyats_testbed_list'))['active'],'none')
        for path in sorted((ROOT/'tests/fixtures/pyats-testbeds').glob('*.json')):
            candidate=fixture(path.stem);name=candidate['name']
            result=await self.call('netclaw_testbed_compose',{'envelope':candidate})
            self.assertEqual(result['status'],'completed',result)
            self.assertEqual((await self.call('pyats_testbed_activate',{'name':name}))['code'],'candidate_requires_successful_schema_and_credential_validation')
            validation=await self.call('pyats_testbed_validate',{'name':name,'check_reachability':False})
            self.assertEqual(validation['status'],'completed',validation)
            self.assertEqual(validation['reachability'],'not_checked')
            self.assertEqual((await self.call('pyats_testbed_activate',{'name':name}))['active'],name)
            devices=await self.call('pyats_list_devices')
            self.assertEqual(len(devices['devices']),1)
            self.assertIn('privateMigration',devices)
            self.assertEqual((await self.call('netclaw_testbed_compose',{'envelope':candidate}))['code'],'candidate_name_already_used')
            self.assertEqual((await self.call('pyats_testbed_delete',{'name':name}))['code'],'active_candidate_cannot_be_deleted')
            self.assertEqual((await self.call('pyats_testbed_list'))['active'],name)
            detail=await self.call('pyats_testbed_get',{'name':name,'as_yaml':True})
            self.assertNotIn(self.env['NETCLAW_PASSWORD'],json.dumps(detail))
        self.assertEqual((await self.call('pyats_testbed_activate',{'name':'static'}))['code'],'no_static_fallback_in_dynamic_mode')
        combined=fixture('cml','combined-cml-netbox');combined['sources']+=fixture('netbox')['sources']
        self.assertEqual((await self.call('netclaw_testbed_compose',{'envelope':combined}))['preview']['devices'],2)
        self.assertEqual((await self.call('pyats_testbed_validate',{'name':combined['name']}))['status'],'completed')
        self.assertEqual((await self.call('pyats_testbed_activate',{'name':combined['name']}))['active'],combined['name'])
        self.assertEqual(len((await self.call('pyats_list_devices'))['devices']),2)
        failed=fixture('netbox','partial-after-active');failed['sources'][0]['complete']=False
        self.assertEqual((await self.call('netclaw_testbed_compose',{'envelope':failed}))['status'],'error')
        self.assertEqual((await self.call('pyats_testbed_list'))['active'],combined['name'])

    @native_case
    async def test_raw_fetch_and_credential_bypass_refused_and_dryrun_not_stored(self):
        for source in ('rest','file','netbox','itential_inventory'):
            value=await self.call('pyats_testbed_build',{'name':'unsafe','source':source})
            self.assertEqual(value['status'],'error')
        e=fixture(name='dryrun')
        result=await self.call('pyats_testbed_build',{'name':e['name'],'source':'inline','data':e,'dry_run':True})
        self.assertEqual(result['status'],'completed',result);self.assertFalse(result['stored'])
        self.assertEqual((await self.call('pyats_testbed_list'))['dynamic'],[])
        result=await self.call('pyats_testbed_build',{'name':e['name'],'source':'inline','data':e,'activate':True})
        self.assertEqual(result['status'],'error')

    @native_case
    async def test_missing_credentials_cannot_activate(self):
        e=fixture(name='missing-credentials');e['credentials']={'username_env':'PYATS_DEVICE_MISSING_USERNAME','password_env':'PYATS_DEVICE_MISSING_PASSWORD','enable_env':'PYATS_DEVICE_MISSING_ENABLE_PASSWORD'}
        self.assertEqual((await self.call('netclaw_testbed_compose',{'envelope':e}))['status'],'completed')
        self.assertEqual((await self.call('pyats_testbed_validate',{'name':e['name']}))['status'],'invalid')
        self.assertEqual((await self.call('pyats_testbed_activate',{'name':e['name']}))['status'],'error')
        self.assertEqual((await self.call('pyats_testbed_list'))['active'],'none')

    async def test_registered_route_tool_real_genie_one_synthetic_read(self):
        from mcp.client.client import Client
        from mcp.client.stdio import stdio_client

        # Import the unmodified selected upstream. Replace only the transport
        # boundary. No usable credentials, remote host or command fallback.
        bridge = self.private / 'offline_endpoint.py'
        keys = self.private / 'known_hosts'
        keys.touch(mode=0o600)
        calls = self.private / 'executions'
        raw = RouteEvidenceTests.raw + ('    198.51.100.2, via GigabitEthernet2/0\n'
                                        '      Route metric is 6, traffic share count is 2\n')
        bridge.write_text(f"""
import sys
from pathlib import Path
from types import SimpleNamespace
from genie.conf.base import Device
sys.path.insert(0, {str(Path(UPSTREAM).parent)!r})
import pyats_mcp_server as upstream
from pyats_mcp_server import *
_STATEFUL = upstream._STATEFUL
_CONN_CACHE_TTL = 0
_log_op = upstream._log_op
_dynamic_testbeds = upstream._dynamic_testbeds
_get_testbed_connection_args = upstream._get_testbed_connection_args
parser = Device(name='edge', os='iosxe', type='router')
def execute(command, **kw):
    with Path({str(calls)!r}).open('a') as log:
        log.write('1')
    return {raw!r}
parser.execute = execute
ssh = dict(protocol='ssh', ip='203.0.113.1', port=22,
           ssh_options='-F /dev/null -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes -o UserKnownHostsFile=' + {str(keys)!r})
edge = SimpleNamespace(name='edge', os='iosxe', custom={{'tenant':'test'}}, connections={{'cli':ssh}},
                       is_connected=lambda: False, execute=execute, parse=parser.parse,
                       state_machine=SimpleNamespace(current_state='enable'))
def _load_testbed():
    return SimpleNamespace(devices={{'edge':edge}})
def _get_device(name):
    options = _get_testbed_connection_args(edge)
    assert name == 'edge' and options['init_config_commands'] == options['init_exec_commands'] == []
    assert options['reconnect'] is False
    return edge
def _disconnect_device(device):
    assert device is edge
""")
        self.params.env.pop('NETCLAW_TESTBED_MODE')
        self.params.env.pop('NETCLAW_TESTBED_SOURCES')
        self.params.env['PYATS_UPSTREAM_SCRIPT'] = str(bridge)
        async with Client(stdio_client(self.params, errlog=self.errors), read_timeout_seconds=60) as client:
            result = await self.call('pyats_run_show_command', {
                'device_name': 'edge', 'command': RouteEvidenceTests.command,
                'output_mode': 'route_evidence', 'timeout': 12, 'retries': 1}, client=client)
        self.assertEqual(result['status'], 'completed', result)
        self.assertEqual(calls.read_text(), '1')
        self.assertTrue(result['parsed'])
        evidence = result['evidence']
        self.assertEqual(evidence['quality'], 'recovered', evidence.get('reasons'))
        self.assertEqual([p['metric'] for p in evidence['paths']], [0, 6])
        self.assertEqual([p['next_hop'] for p in evidence['paths']], ['198.51.100.1', '198.51.100.2'])
        sys.path.insert(0, str(ROOT / 'mcp-servers/reachability-mcp'))
        self.addCleanup(sys.path.pop, 0)
        from reachability import analyze, normalize
        request = normalize(dict(source='203.0.113.9', destination='192.0.2.10', protocol='icmp',
                                 vrf='BLUE', tenant='test', source_device='edge'))
        result = analyze(request, {'route_lookups': [evidence]})
        self.assertEqual(result.verdict.value, 'INDETERMINATE')
        self.assertEqual(len(result.route_lookups[0]['paths']), 2)
        self.assertEqual(calls.read_text(), '1')

    async def test_static_default_keeps_operator_inventory_and_refuses_dynamic_composition(self):
        from mcp.client.client import Client
        from mcp.client.stdio import stdio_client
        static=Path(self.env['PYATS_TESTBED_PATH'])
        static.write_text('devices:\n  static-router:\n    os: iosxe\n    type: router\n    connections:\n      cli:\n        protocol: ssh\n        ip: 192.0.2.254\n        port: 22\n')
        before=static.read_bytes()
        self.params.env.pop('NETCLAW_TESTBED_MODE');self.params.env.pop('NETCLAW_TESTBED_SOURCES')
        async with Client(stdio_client(self.params,errlog=self.errors),read_timeout_seconds=60) as client:
            self.assertEqual((await self.call('pyats_testbed_list',client=client))['active'],'static')
            self.assertEqual(len((await self.call('pyats_list_devices',client=client))['devices']),1)
            self.assertEqual((await self.call('pyats_testbed_activate',{'name':'static'},client=client))['status'],'completed')
            self.assertEqual((await self.call('netclaw_testbed_compose',{'envelope':fixture()},client=client))['code'],
                'select_dynamic_mode_and_sources_before_composition')
        self.assertEqual(static.read_bytes(),before)

    @native_case
    async def test_restart_is_empty_and_one_process_cli_works(self):
        from mcp.client.client import Client
        from mcp.client.stdio import stdio_client
        e=fixture(name='cli-fixture')
        await self.call('netclaw_testbed_compose',{'envelope':e})
        async with Client(stdio_client(self.params,errlog=self.errors),read_timeout_seconds=60) as other:
            listing=await self.call('pyats_testbed_list',client=other)
            self.assertEqual(listing['active'],'none');self.assertEqual(listing['dynamic'],[])
        file=self.private/'candidate.json';file.write_text(json.dumps(e));file.chmod(0o600)
        # Explicit empty selected environment prevents owner/source env import.
        envfile=Path(self.env['NETCLAW_RUNTIME_ENV']);envfile.write_text('');envfile.chmod(0o600)
        for activate in (False,True):
            command=[sys.executable,str(ROOT/'scripts/pyats-testbed-session.py'),'--input',str(file)]
            if activate:command.append('--activate')
            process=await asyncio.to_thread(subprocess.run,command,env=self.env,capture_output=True,text=True,timeout=60)
            self.assertEqual(process.returncode,0,process.stdout+process.stderr[-500:])
            value=json.loads(process.stdout);self.assertEqual(value['deviceIO'],'none')
            self.assertNotIn(self.env['NETCLAW_PASSWORD'],process.stdout)
            if activate:self.assertEqual(value['activation']['active'],e['name'])
            else:self.assertEqual(value['activation'],'not_requested')


class ConcurrencyGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_activation_does_not_race_inflight_operation(self):
        from types import SimpleNamespace
        spec=importlib.util.spec_from_file_location('managed_testbed',ROOT/'scripts/pyats-managed.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        server=SimpleNamespace(task_runtime=SimpleNamespace(jobs={}))
        guard=module.ManagedTestbeds(server,{'NETCLAW_TESTBED_MODE':'dynamic','NETCLAW_TESTBED_SOURCES':'structured'})
        async with guard.lock:
            value=json.loads(await guard.call('pyats_testbed_activate',{'name':'candidate'}))
        self.assertEqual(value['code'],'inventory_busy_retry_after_operations_complete')


class RouteEvidenceTests(unittest.IsolatedAsyncioTestCase):
    """The fake endpoint has no transport. A second execute fails the test."""
    command = 'show ip route vrf BLUE 192.0.2.10'
    raw = ('Routing Table: BLUE\nRouting entry for 192.0.2.10/32\n'
           '  Known via "static", distance 1, metric 0\n  Routing Descriptor Blocks:\n'
           '  * 198.51.100.1, via Port-channel1.500\n'
           '      Route metric is 0, traffic share count is 1\n')

    def setUp(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve()
        keys = self.root / 'known_hosts'
        keys.touch(mode=0o600)
        connection = {'protocol': 'ssh', 'ip': '203.0.113.1', 'port': 22,
                      'ssh_options': '-F /dev/null -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes '
                                     '-o UserKnownHostsFile=' + str(keys)}
        self.device = SimpleNamespace(name='edge', os='iosxe', custom={'tenant': 'test'}, connections={'cli': connection},
                                      is_connected=lambda: False, execute=Mock(side_effect=[self.raw]),
                                      state_machine=SimpleNamespace(current_state='enable'))
        row = {'ip': '192.0.2.10', 'mask': '32', 'known_via': 'static', 'distance': '1', 'metric': '0',
               'paths': {0: {'metric': '0', 'share_count': '1'}}}
        self.device.parse = Mock(return_value={'entry': {'192.0.2.10/32': row}, 'routing_table': 'BLUE'})
        tb = SimpleNamespace(devices={'edge': self.device})
        self.server = SimpleNamespace(task_runtime=SimpleNamespace(jobs={}), _CONN_CACHE_TTL=0,
            _load_testbed=lambda: tb, _get_testbed_connection_args=lambda _: {}, _log_op=Mock(),
            _dynamic_testbeds=SimpleNamespace(active_entry=lambda: None), validate_show_command=lambda _: None,
            _get_device=Mock(return_value=self.device), _disconnect_device=Mock())
        spec = importlib.util.spec_from_file_location('managed_testbed', ROOT / 'scripts/pyats-managed.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.audit = self.server._log_op
        self.guard = module.ManagedTestbeds(self.server, {'NETCLAW_TESTBED_MODE': 'static'})

    async def query(self, **kw):
        args = dict(device_name='edge', command=self.command, timeout=15, retries=1, output_mode='route_evidence')
        args.update(kw)
        return json.loads(await self.guard.call('pyats_run_show_command', args))

    async def test_only_one_authorized_read(self):
        result = await self.query()
        self.assertEqual(result['evidence']['quality'], 'recovered')
        self.assertEqual(result['evidence']['context']['tenant'], 'test')
        self.assertNotIn('Routing Descriptor', json.dumps(result))
        self.device.execute.assert_called_once_with(self.command, timeout=15)
        self.device.parse.assert_called_once_with(self.command, output=self.raw)
        self.server._disconnect_device.assert_called_once()
        self.audit.assert_called_once()

    async def test_validate_before_connect_and_retain_inline_behavior(self):
        async def inline(**kwargs):
            self.assertNotIn('output_mode', kwargs)
            return '{"status":"inline"}'
        self.guard.original['pyats_run_show_command'] = inline
        self.assertEqual((await self.query(output_mode='inline'))['status'], 'inline')
        for change in (dict(command='show ip route'), dict(command=self.command + ' | include pass'),
                       dict(command='show ip route vrf write 192.0.2.1'), dict(command=self.command + '\nreload'),
                       dict(output_mode='other'), dict(retries=2), dict(timeout=0), dict(timeout=121),
                       dict(tenant='forged'), dict(device_name='unknown')):
            self.server.validate_show_command = lambda c: 'denied' if 'write' in c else None
            self.assertEqual((await self.query(**change))['status'], 'error')
        self.device.connections['cli'].pop('ssh_options')
        self.assertEqual((await self.query())['status'], 'error')
        self.server._get_device.assert_not_called()
        self.device.execute.assert_not_called()

    async def test_parser_error_does_not_reexecute_or_return_raw(self):
        self.device.parse.side_effect = ValueError('SENSITIVE')
        result = await self.query()
        self.assertFalse(result['parsed'])
        self.assertEqual(result['evidence']['quality'], 'incomplete')
        self.assertNotIn('SENSITIVE', json.dumps(result) + str(self.audit.call_args))
        self.device.execute.assert_called_once()

    async def test_truncated_input_never_reaches_parser(self):
        self.device.execute.side_effect = [self.raw + '--More--']
        result = await self.query()
        self.assertEqual(result['evidence']['quality'], 'truncated')
        self.device.parse.assert_not_called()

    async def test_cancellation_keeps_activation_lock_until_read_finishes(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        def blocked(*args, **kw):
            entered.set()
            release.wait(3)
            return self.raw
        self.device.execute.side_effect = blocked
        task = asyncio.create_task(self.query())
        self.assertTrue(await asyncio.to_thread(entered.wait, 2))
        task.cancel()
        await asyncio.sleep(0)
        self.assertTrue(self.guard.lock.locked())
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.server._disconnect_device.assert_called_once()
        self.assertFalse(self.guard.lock.locked())


if __name__=='__main__':unittest.main()
