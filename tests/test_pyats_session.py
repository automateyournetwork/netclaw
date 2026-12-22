"""Persistent session boundary tests; synthetic state only."""
import asyncio
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts/lib'))
from pyats_session import BearerAuth, ReadCancellation, binding, publish, read


class SessionTests(unittest.TestCase):
    def test_binding_private_file_expiry_and_no_implicit_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'session.json'
            identity=binding({'NETCLAW_CHANGE_ROOT':directory},Path(sys.executable),Path(__file__))
            value={'schema':1,'pid':os.getpid(),'port':20481,'token':'a'*64,'binding':identity,'expires':time.time()+60}
            publish(path,value)
            self.assertEqual(read(path,identity),value)
            with self.assertRaises(FileExistsError):publish(path,value)
            with self.assertRaises(ValueError):read(path,'another-installation')
            path.chmod(0o644)
            with self.assertRaises(ValueError):read(path,identity)
            path.chmod(0o600)
            value['expires']=time.time()-1;path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):read(path,identity)
            link=path.with_name('linked.json');link.symlink_to(path)
            with self.assertRaises(OSError):read(link,identity)

    def test_private_read_cancellation_before_and_during_dispatch(self):
        async def run():
            signal = ContextVar('signal', default=None)
            observed = []
            sent = []
            entered, release = asyncio.Event(), asyncio.Event()

            async def echo(scope, receive, send):
                entered.set()
                await release.wait()
                observed.append(signal.get().is_set())

            async def send(response):
                if 'status' in response:
                    sent.append(response['status'])

            cancel = ReadCancellation(echo, signal)
            auth = BearerAuth(cancel, 'a'*64)

            async def invoke(header, key, bearer=b'a'*64):
                await auth({'type':'http', 'method':'POST', 'headers':[
                    (b'authorization', b'Bearer '+bearer), (header, key)]}, None, send)

            running = asyncio.create_task(invoke(b'x-netclaw-read', b'e'*64))
            await asyncio.wait_for(entered.wait(), 1)
            await invoke(b'x-netclaw-cancel', b'e'*64, b'bad')
            self.assertFalse(cancel.pending[b'e'*64].is_set())
            await invoke(b'x-netclaw-cancel', b'f'*64)
            self.assertFalse(cancel.pending[b'e'*64].is_set())
            await invoke(b'x-netclaw-cancel', b'e'*64)
            release.set()
            await running
            await invoke(b'x-netclaw-read', b'f'*64)
            await invoke(b'x-netclaw-read', b'd'*64)
            await invoke(b'x-netclaw-read', b'invalid')
            self.assertEqual(observed, [True, True, False])
            self.assertEqual(sent, [401, 202, 202, 400])
            self.assertEqual(cancel.pending, {})
            self.assertIsNone(signal.get())
        asyncio.run(run())

    def test_auth_precedes_all_mcp_methods(self):
        async def run():
            called=[];sent=[]
            async def app(scope,receive,send):called.append(scope['type'])
            async def send(value):sent.append(value)
            auth=BearerAuth(app,'b'*64)
            for headers in ([],[(b'authorization',b'Bearer wrong')],
                            [(b'authorization',b'Bearer '+b'b'*64)]*2):
                sent.clear();await auth({'type':'http','headers':headers},None,send)
                self.assertEqual(sent[0]['status'],401);self.assertEqual(called,[])
                self.assertEqual(dict(sent[0]['headers'])[b'www-authenticate'], b'Bearer')
            await auth({'type':'http','headers':[(b'authorization',b'Bearer '+b'b'*64)]},None,send)
            await auth({'type':'lifespan'},None,send)
            self.assertEqual(called,['http','lifespan'])
        asyncio.run(run())


if __name__=='__main__':unittest.main()
