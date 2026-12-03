#!/usr/bin/env python3
"""Add the named member's one-command permit to the existing pinned pyATS broker."""
import importlib.util
import os
from pathlib import Path
import runpy
import socket
import sys
import time


def confirm_command():
    with socket.socket(socket.AF_UNIX) as channel:
        channel.settimeout(5)
        channel.connect(os.environ['NETCLAW_NAMED_COMMAND_SOCKET'])
        channel.sendall(os.environ['NETCLAW_NAMED_COMMAND_NONCE'].encode('ascii') + b'\n')
        with channel.makefile('rb') as reader:
            response = reader.readline(40)
    if not response.endswith(b'\n') or not response[:-1].isdigit() or time.monotonic_ns() >= int(response):
        raise ValueError('device_command_refused')


def main():
    # The ordinary broker validates its implementation, approved inputs, host key and endpoint.
    # Its existing before_execute seam is the final step before actual.execute().
    source = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location('protected_pyats', source / 'lib' / 'protected_pyats.py')
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    execute_once = adapter.execute_once

    def guarded(*args, **kwargs):
        return execute_once(*args, **kwargs, before_execute=confirm_command)

    adapter.execute_once = guarded
    sys.modules['protected_pyats'] = adapter
    runpy.run_path(str(source / 'protected-tool-broker.py'), run_name='__main__')


if __name__ == '__main__':
    main()
