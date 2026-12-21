"""One named investigation. Admission, reuse and accounting precede provider dispatch."""
from __future__ import annotations

import os
import sqlite3
import stat
import threading
import time
import uuid
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from . import evidence_contract as flow_contract
from .evidence_contract import ObservationError, digest, number
from .model import Budget


class Denied(Exception):
    """A short, content-free reason safe for the affected operator."""


def require(ok, reason):
    if not ok:
        raise Denied(reason)


@dataclass(frozen=True)
class Receipt:
    """Trusted adapter receipt for a dispatch, including underlying work."""
    item: dict
    commands: int
    tools: int


class Journal:
    """A claimed query remains fenced after a timeout, crash or malformed receipt.

    One short transaction per transition, never across a provider call. No raw
    input, evidence, command, credential, address or model-selected identifier.
    """

    def __init__(self, path):
        path = Path(path)
        folder = path.parent.stat()
        require(path.is_absolute() and path.parent.resolve()==path.parent and stat.S_ISDIR(folder.st_mode)
                and folder.st_uid==os.getuid() and not folder.st_mode & 0o077, 'private_journal_required')
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid()
                    and info.st_nlink==1 and not info.st_mode & 0o077, 'private_journal_required')
        finally:
            os.close(fd)
        self.path = path
        self._write('CREATE TABLE IF NOT EXISTS calls('
                    'nonce TEXT PRIMARY KEY, request TEXT, started INTEGER, completed INTEGER, outcome TEXT)')
        self._write('CREATE UNIQUE INDEX IF NOT EXISTS outstanding ON calls(request) WHERE completed IS NULL')

    def _write(self, sql, params=()):
        db = sqlite3.connect(self.path, timeout=.25)
        try:
            with db:
                return db.execute(sql, params).rowcount
        finally:
            db.close()

    def claim(self, key, nonce, now):
        try:
            self._write('INSERT INTO calls(nonce,request,started) VALUES(?,?,?)', (nonce,key,now))
        except sqlite3.IntegrityError:
            raise Denied('prior_outcome_unknown') from None
        except sqlite3.Error:
            raise Denied('journal_unavailable') from None

    def finish(self, nonce, item, now):
        require(self._write('UPDATE calls SET completed=?,outcome=? WHERE nonce=? AND completed IS NULL',
                            (now,digest(item),nonce)) == 1, 'journal_unavailable')


class Broker:
    """Single-flight host with an immutable per-request ceiling and no built-in transport.

    authorize(subject, binding, query) must check current policy, including the
    profile revision and the exact resource. The caller supplies a trusted
    invoke(binding, query, remaining_seconds) returning a metered Receipt.
    """

    def __init__(self, document, subject, *, authorize, invoke=None, clock=None, journal=None, budget=None,
                 contract=flow_contract):
        self.clock = clock or (lambda: time.time_ns()//1000000)
        # The trusted host chooses a contract. No selector or import path comes from an MCP call.
        self.contract = contract
        self.doc = doc = self.contract.profile(document)
        self.subject = subject
        require(doc['subject']==subject and self.clock()<doc['expires_ms'], 'profile_denied')
        self.revision = digest(doc)
        self.authorize, self.invoke, self.journal = authorize, invoke, journal
        limits = doc['limits']
        self.age = limits['age_ms']
        self.budget = budget if budget is not None else Budget(
            max_device_queries=limits['devices'], max_commands=limits['commands'],
            max_seconds=limits['seconds'], max_tool_calls=limits['tools'], max_result_tokens=limits['tokens'])
        # An outer budget can only narrow the approved profile. The planner
        # runs sequentially to avoid querying branches that evidence rules out.
        for name, key in (('max_device_queries','devices'), ('max_commands','commands'),
                          ('max_seconds','seconds'), ('max_tool_calls','tools'), ('max_result_tokens','tokens')):
            v = getattr(self.budget,name)
            if v == 0 and name=='max_result_tokens':
                v = limits[key]
            setattr(self.budget,name,min(v,limits[key]))
        self.budget.max_concurrency, self.budget.max_retries = 1, 0
        self.bindings = {(r['resource'],r['capability']):r for r in doc['bindings']}
        self.archive = {}
        for item in doc['archive']:
            q = self.contract.check_demand(doc,item.get('query') if isinstance(item,dict) else None)
            self.archive.setdefault(digest(q),[]).append(item)
        self.cache, self.spent, self.resources = {}, set(), set()
        self.stats = dict(cache_hits=0, archive_hits=0, stale=0, unknown=0,
                          reserved_commands=0, reserved_tools=0, confirmed_commands=0, confirmed_tools=0)
        self.lock = threading.Lock()
        self._used = {}
        self._captures = {}
        self._grants = {}

    def remaining(self):
        return min(self.budget.max_seconds-(time.monotonic()-self.budget.started),
                   (self.doc['expires_ms']-self.clock())/1000)

    def permitted(self, binding, query, *, disclosure=False):
        try:
            accepted = self.authorize(self.subject,deepcopy(binding),deepcopy(query))
        except Exception:
            accepted = False
        require(accepted is True and self.doc['subject']==self.subject, 'evidence_denied')
        require(self.clock() < self.doc['expires_ms'], 'profile_expired')
        if not disclosure:
            require(self.remaining() > 0, 'time_budget')

    def verify_disclosure(self):
        """Do not return an earlier observation after an identity or policy change."""
        with self.lock:
            require(self.clock() < self.doc['expires_ms'], 'profile_expired')
            for binding,query in self._grants.values():
                self.permitted(binding,query,disclosure=True)
            for binding, query, when in self._used.values():
                self.permitted(binding,query,disclosure=True)
                require(0 <= self.clock()-when <= self.age, 'observation_expired')

    def admit(self, query):
        q = self.contract.check_demand(self.doc,query)
        binding = self.bindings.get((q['resource'],q['capability']))
        require(binding is not None, 'capability_unavailable')
        with self.lock:
            self.permitted(binding,q)
            self._grants[digest(q)] = binding,q

    def supports(self, device, cap):
        return (device,cap) in self.bindings

    def _reserve(self, binding):
        device, commands, tools = binding['resource'], binding['commands'], binding['tools']
        b = self.budget
        with b._lock:
            require(self.remaining()>0, 'time_budget')
            require(b.tool_calls + tools <= b.max_tool_calls, 'tool_call_budget')
            require(b.commands + commands <= b.max_commands, 'command_budget')
            if device not in self.resources:
                require(b.device_queries + 1 <= b.max_device_queries, 'device_query_budget')
                self.resources.add(device)
                b.device_queries += 1
            b.commands += commands
            b.tool_calls += tools
        self.stats['reserved_commands'] += commands
        self.stats['reserved_tools'] += tools

    def _deliver(self, key, item, binding, query):
        self.permitted(binding,query)
        require(0 <= self.clock()-item['observed_ms'] <= self.age, 'observation_expired')
        cid = (item['integration'], item['capture'])
        fingerprint = digest(item)
        require(self._captures.setdefault(cid, fingerprint) == fingerprint, 'conflicting_capture')
        self._used[fingerprint] = binding,query,item['observed_ms']
        self.cache[key] = deepcopy(item)
        return deepcopy(item)

    def _reuse(self, key, query, binding):
        if key in self.cache:
            value = self.cache[key]
            if 0 <= self.clock()-value['observed_ms'] <= self.age:
                self.stats['cache_hits'] += 1
                return self._deliver(key,value,binding,query)
            self.cache.pop(key)
        current = []
        for raw in self.archive.get(key, ()):
            when = number(raw.get('observed_ms'),1)
            require(when <= self.clock(), 'future_observation')
            if self.clock() - when > self.age:
                self.stats['stale'] += 1
                continue
            item = self.contract.observation(raw,binding,query,self.clock(),self.age)
            current.append(item)
        if not current:
            return None
        require(len({digest([i['fact'],i['quality'],i['classification']]) for i in current})==1,
                'conflicting_observations')
        result = max(current,key=lambda i:i['observed_ms'])
        require(result['quality']!='conflicting', 'conflicting_observations')
        self.stats['archive_hits'] += 1
        return self._deliver(key,result,binding,query)

    def _collect(self, key, query, binding):
        require(self.doc['mode']=='adaptive' and binding['adapter']!='archive' and callable(self.invoke),
                'evidence_unavailable')
        require(key not in self.spent and self.stats['unknown']==0, 'prior_outcome_unknown')
        self.permitted(binding,query)
        self._reserve(binding)
        nonce = uuid.uuid4().hex
        # Exclude mutable archive data and a client request ID from the fence.
        fence = digest([self.subject, self.doc['id'], binding['integration'], binding['tool'], query])
        if self.journal is not None:
            try:
                self.journal.claim(fence,nonce,self.clock())
            except Denied:
                self.stats['unknown'] += 1
                raise
        self.spent.add(key)
        response = []
        done = threading.Event()

        def dispatch():
            try:
                self.permitted(binding,query)
                response.append(self.invoke(deepcopy(binding),deepcopy(query),self.remaining()))
            except Exception:
                # A tool exception may include secrets or the device command.
                pass
            finally:
                done.set()

        try:
            worker = threading.Thread(target=dispatch, name='evidence-read', daemon=True)
            worker.start()
            require(done.wait(max(0,self.remaining())) and response, 'outcome_unknown')
            receipt = response[0]
            require(isinstance(receipt,Receipt), 'invalid_receipt')
            number(receipt.commands,0,binding['commands'])
            number(receipt.tools,1,binding['tools'])
            self.permitted(binding,query)
            item = self.contract.observation(receipt.item,binding,query,self.clock(),self.age)
            if self.journal is not None:
                self.journal.finish(nonce,item,self.clock())
            self.stats['confirmed_commands'] += receipt.commands
            self.stats['confirmed_tools'] += receipt.tools
            self.spent.discard(key)
        except Denied:
            self.stats['unknown'] += 1
            raise
        except Exception:
            self.stats['unknown'] += 1
            raise Denied('outcome_unknown') from None
        # A valid, metered provider report of a conflict is a known outcome,
        # never a usable observation or an uncertain dispatch to retry.
        require(item['quality']!='conflicting','conflicting_observations')
        return self._deliver(key,item,binding,query)

    def resolve(self, query):
        """Expose only a fixed admission outcome across isolated package imports."""
        try:
            return self.request(query), None
        except Denied as exc:
            return None, str(exc)

    def request(self, query):
        """Resolve one fact. No command, path, endpoint or approval is accepted here."""
        try:
            q = self.contract.check_demand(self.doc,query)
            binding = self.bindings.get((q['resource'],q['capability']))
            require(binding is not None, 'capability_unavailable')
            key = digest(q)
            with self.lock:
                self.permitted(binding,q)
                value = self._reuse(key,q,binding)
                return value if value is not None else self._collect(key,q,binding)
        except (ObservationError, KeyError, TypeError, ValueError, OverflowError):
            raise Denied('invalid_evidence') from None
