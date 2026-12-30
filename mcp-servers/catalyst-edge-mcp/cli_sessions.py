"""Reuse of the Border's own SSH sessions for `show` commands. One login per command meant about one login a second, and every login writes
several syslog lines on the router. A session is kept only when it is provably clean: the last answer ended in this session's exact prompt."""
from __future__ import annotations
import threading, time


class SessionPool:
    def __init__(self, max_idle=3, idle_s=30.0, max_age_s=300.0, clock=time.monotonic):
        self.max_idle, self.idle_s, self.max_age_s, self.clock = max_idle, idle_s, max_age_s, clock
        self._idle, self._lock, self._timer = [], threading.Lock(), None      # [(key, session, idle since)]

    def _fresh(self, session, since):
        now = self.clock()
        return session.alive() and now - since < self.idle_s and now - session.born < self.max_age_s

    def _drop_stale(self):
        """Caller holds the lock. Returns the sessions to close once the lock is released."""
        stale = [e for e in self._idle if not self._fresh(e[1], e[2])]
        self._idle = [e for e in self._idle if e not in stale]
        return [e[1] for e in stale]

    def take(self, key):
        """An idle session of this login, for the caller alone, or None."""
        with self._lock:
            stale = self._drop_stale()
            hit = next((e for e in reversed(self._idle) if e[0] == key), None)
            if hit:
                self._idle.remove(hit)
        for s in stale:
            s.close()
        return hit[1] if hit else None

    def give(self, key, session):
        with self._lock:
            stale = self._drop_stale()
            keep = len(self._idle) < self.max_idle and self._fresh(session, self.clock())
            if keep:
                self._idle.append((key, session, self.clock()))
                self._arm()
        for s in stale + ([] if keep else [session]):
            s.close()

    def _arm(self):
        """Caller holds the lock. Idle sessions are closed on time even when no further command comes."""
        if self._timer is None:
            self._timer = threading.Timer(self.idle_s + 0.5, self._sweep)
            self._timer.daemon = True
            self._timer.start()

    def _sweep(self):
        with self._lock:
            self._timer = None
            stale = self._drop_stale()
            if self._idle:
                self._arm()
        for s in stale:
            s.close()

    def close_all(self):
        with self._lock:
            gone, self._idle = [e[1] for e in self._idle], []
        for s in gone:
            s.close()


POOL = SessionPool()
