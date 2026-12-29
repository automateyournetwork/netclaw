"""Bounded owned subprocesses. Output is discarded unless the caller names a
private log file inside the owned home (component installs only)."""
import os
import selectors
import subprocess
import time

from setup_schema import Invalid


class WriterUncertain(Invalid):
    def __init__(self):
        super().__init__('writer_outcome_unknown')


def open_log(path):
    """Append-only private log file; never follows a symlink."""
    return os.open(path, os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW|os.O_CLOEXEC, 0o600)


def run(arguments, *, cwd, env, timeout=60, limit=1024*1024, lock_fds=(), started=None, capture=False, log=None):
    if not arguments or any(not isinstance(a,str) or '\0' in a for a in arguments):
        raise Invalid('invalid_argument_vector')
    sink = open_log(log) if log is not None else subprocess.DEVNULL
    try:
        process = subprocess.Popen(arguments, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE if capture else sink,
                                   stderr=sink, start_new_session=True,
                                   pass_fds=tuple(lock_fds))
    finally:
        if log is not None:os.close(sink)
    if started:
        started({'pid': process.pid, 'group': process.pid})
    deadline, output = time.monotonic()+timeout, bytearray()
    if not capture:
        try:
            return {'returncode': process.wait(timeout=timeout), 'stdout': b''}
        except subprocess.TimeoutExpired:
            # This child retains the writer locks. A timeout never implies the
            # effect was absent, and setup does not kill installed services.
            raise WriterUncertain() from None
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while selector.get_map():
            if time.monotonic() >= deadline:
                process.stdout.close()
                raise WriterUncertain()
            for key, _ in selector.select(min(0.1, max(0, deadline-time.monotonic()))):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    selector.unregister(key.fileobj); key.fileobj.close(); continue
                output.extend(chunk)
                if len(output) > limit:
                    process.stdout.close()
                    raise WriterUncertain()
    try:
        code = process.wait(timeout=max(0.01, deadline-time.monotonic()))
    except subprocess.TimeoutExpired:
        raise WriterUncertain() from None
    return {'returncode': code, 'stdout': bytes(output)}
