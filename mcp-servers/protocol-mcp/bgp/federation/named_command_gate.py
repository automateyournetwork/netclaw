"""A private one-use local channel from the fixed SSH command to the enrolled machine."""

import asyncio
from contextlib import asynccontextmanager, suppress
import hmac
import os
from pathlib import Path
import secrets
import tempfile
import time


@asynccontextmanager
async def command_gate(authorize):
    nonce = secrets.token_hex(32)
    spent = False
    tasks = set()

    async def confirm(reader, writer):
        nonlocal spent
        try:
            token = await asyncio.wait_for(reader.readuntil(b'\n'), 2)
            if spent or not hmac.compare_digest(token, nonce.encode('ascii') + b'\n'):
                return
            spent = True
            # The member returns the remaining lifetime of a freshly signed, consumed permit.
            remaining = await asyncio.wait_for(authorize(), 4)
            if remaining > 0:
                deadline = time.monotonic_ns() + int(min(remaining, 1) * 1_000_000_000)
                writer.write(str(deadline).encode('ascii') + b'\n')
                await writer.drain()
        except Exception:
            # Every failed policy read, closed attachment or invalid challenge closes the private channel.
            return
        finally:
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

    def accept(reader, writer):
        task = asyncio.create_task(confirm(reader, writer))
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    with tempfile.TemporaryDirectory(prefix='nc-r17-', dir='/tmp') as directory:
        path = Path(directory) / 'command'
        server = await asyncio.start_unix_server(accept, path=path, limit=80)
        os.chmod(path, 0o600)
        try:
            yield {'NETCLAW_NAMED_COMMAND_SOCKET': str(path), 'NETCLAW_NAMED_COMMAND_NONCE': nonce}
        finally:
            server.close()
            await server.wait_closed()
            for task in tuple(tasks):
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
