"""Server-side execution budget accounting for enterprise agents (spec 239, issue #472 7.5/7.6).

Standalone and NOT yet consumed by the signed protected contract: that still fixes two
inference calls and one tool call. This module is the tested core a later reviewed contract
version can call. Standard library only. Fails closed: the first breach latches the budget,
later charges are refused, and every refusal is a fixed code with no echo of caller values.
A child budget is carved out of its parent, so a sub-agent can never spend more than the
initiating user's remaining budget.
"""
import threading
import time

KEYS = ('max_model_calls', 'max_input_tokens', 'max_output_tokens', 'max_tool_calls',
        'max_wall_seconds', 'max_output_bytes', 'max_devices')


class BudgetExceeded(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _count(value):
    return type(value) is int and value >= 0


class Budget:
    def __init__(self, limits, *, clock=time.monotonic, parent=None):
        if not isinstance(limits, dict) or set(limits) != set(KEYS) or not all(type(v) is int and v > 0 for v in limits.values()):
            raise BudgetExceeded('budget_invalid')
        self._limits, self._clock, self._parent = dict(limits), clock, parent
        self._start = clock()
        self._used = dict.fromkeys(('model_calls', 'input_tokens', 'output_tokens', 'tool_calls', 'output_bytes'), 0)
        self._devices = set()
        self._latched = None
        self._unknown = False
        self._lock = threading.Lock()

    # -- internals ---------------------------------------------------------
    def _refuse(self, code):
        self._latched = self._latched or code
        raise BudgetExceeded(code)

    def _guard(self):
        if self._latched:
            raise BudgetExceeded(self._latched)
        if self._unknown:
            raise BudgetExceeded('unknown_outcome_no_replay')
        if self._clock() - self._start > self._limits['max_wall_seconds']:
            self._refuse('time_exceeded')

    def _within(self, name, amount, limit_key, code):
        if not _count(amount):
            self._refuse('budget_invalid')
        if self._used[name] + amount > self._limits[limit_key]:
            self._refuse(code)

    # -- charges (each also charges the parent, atomically enough for one process) ----
    def charge_model_call(self, input_tokens, output_tokens):
        with self._lock:
            self._guard()
            self._within('model_calls', 1, 'max_model_calls', 'model_calls_exceeded')
            self._within('input_tokens', input_tokens, 'max_input_tokens', 'input_tokens_exceeded')
            self._within('output_tokens', output_tokens, 'max_output_tokens', 'output_tokens_exceeded')
            if self._parent:
                self._parent.charge_model_call(input_tokens, output_tokens)
            self._used['model_calls'] += 1
            self._used['input_tokens'] += input_tokens
            self._used['output_tokens'] += output_tokens

    def charge_tool_call(self, device=None):
        with self._lock:
            self._guard()
            self._within('tool_calls', 1, 'max_tool_calls', 'tool_calls_exceeded')
            if device is not None and device not in self._devices and len(self._devices) + 1 > self._limits['max_devices']:
                self._refuse('device_scope_exceeded')
            if self._parent:
                self._parent.charge_tool_call(device)
            self._used['tool_calls'] += 1
            if device is not None:
                self._devices.add(device)

    def charge_output(self, nbytes):
        with self._lock:
            self._guard()
            self._within('output_bytes', nbytes, 'max_output_bytes', 'output_size_exceeded')
            if self._parent:
                self._parent.charge_output(nbytes)
            self._used['output_bytes'] += nbytes

    # -- delegation --------------------------------------------------------
    def child(self, limits):
        """A sub-agent budget. Every limit is capped to what the parent has left."""
        with self._lock:
            self._guard()
            remaining = self.remaining()
            capped = {k: min(limits[k], remaining[k]) if k in limits else remaining[k] for k in KEYS}
            if not all(v > 0 for v in capped.values()):
                self._refuse('no_budget_left_to_delegate')
            return Budget(capped, clock=self._clock, parent=self)

    def mark_unknown_outcome(self):
        """An execution whose result is unknown must not be replayed under this budget."""
        with self._lock:
            self._unknown = True

    # -- reporting ---------------------------------------------------------
    def remaining(self):
        elapsed = int(self._clock() - self._start)
        out = {'max_model_calls': self._limits['max_model_calls'] - self._used['model_calls'],
               'max_input_tokens': self._limits['max_input_tokens'] - self._used['input_tokens'],
               'max_output_tokens': self._limits['max_output_tokens'] - self._used['output_tokens'],
               'max_tool_calls': self._limits['max_tool_calls'] - self._used['tool_calls'],
               'max_wall_seconds': self._limits['max_wall_seconds'] - elapsed,
               'max_output_bytes': self._limits['max_output_bytes'] - self._used['output_bytes'],
               'max_devices': self._limits['max_devices'] - len(self._devices)}
        return {k: max(v, 0) for k, v in out.items()}

    @property
    def exhausted(self):
        return self._latched
