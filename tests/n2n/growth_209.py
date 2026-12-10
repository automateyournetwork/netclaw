"""Spec 209 T046 / SC-005: shared helpers for the deterministic growth harness.

Three simulated years from 2027-01-01 with a fixed clock and ``random.Random(209)``. The
workload size comes from ``NETCLAW_GROWTH_PROFILE`` (``pr`` on every PR, ``nightly`` in the
R20B nightly job). Events are generated in bulk through the same tables production writes;
retention sweeps, sign-in and every measurement use the real code.
"""
import builtins
import os
import random
import sqlite3
import statistics
import time
from contextlib import contextmanager
from datetime import datetime, timezone

START_MS = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
DAY_MS = 86_400_000
DAYS = 1095
ACCOUNTS = 100
PROFILES = {
    # refresh events per user per day, refused logins per day, team-knowledge submissions (HA)
    'pr': {'refresh': 12, 'refused': 1000, 'knowledge': 12_000},
    'nightly': {'refresh': 96, 'refused': 1000, 'knowledge': 12_000},
}


def profile():
    name = os.environ.get('NETCLAW_GROWTH_PROFILE', 'pr')
    if name not in PROFILES:
        raise ValueError(f'NETCLAW_GROWTH_PROFILE must be one of {sorted(PROFILES)}')
    return name, PROFILES[name]


def rng():
    return random.Random(209)


class Clock:
    """A settable millisecond clock shared by the authority and the sweeper."""

    def __init__(self, ms=START_MS):
        self.ms = ms

    def __call__(self):
        return self.ms

    def day(self):
        return (self.ms - START_MS) // DAY_MS


def median_ms(call, samples):
    times = []
    for _ in range(samples):
        started = time.perf_counter()
        call()
        times.append((time.perf_counter() - started) * 1000)
    return statistics.median(times)


@contextmanager
def statement_counter():
    """Count SQL statements executed on every sqlite3 connection opened inside the block."""
    counts = []
    real = sqlite3.connect

    def connect(*args, **kwargs):
        conn = real(*args, **kwargs)
        conn.set_trace_callback(lambda _sql: counts.append(1))
        return conn
    sqlite3.connect = connect
    try:
        yield counts
    finally:
        sqlite3.connect = real


@contextmanager
def opened_paths():
    """Record every path opened through ``open``/``os.open`` inside the block."""
    seen = []
    real_open, real_os_open = builtins.open, os.open

    def tracked_open(file, *args, **kwargs):
        if isinstance(file, (str, bytes, os.PathLike)):
            seen.append(os.fsdecode(file))
        return real_open(file, *args, **kwargs)

    def tracked_os_open(path, *args, **kwargs):
        seen.append(os.fsdecode(path))
        return real_os_open(path, *args, **kwargs)
    builtins.open, os.open = tracked_open, tracked_os_open
    try:
        yield seen
    finally:
        builtins.open, os.open = real_open, real_os_open


def file_bytes(path):
    """A database and its sidecars."""
    total = 0
    for suffix in ('', '-wal', '-journal', '-shm'):
        candidate = str(path) + suffix
        if os.path.exists(candidate):
            total += os.path.getsize(candidate)
    return total
