import threading, time
import listeners as L


class Reg:
    def __init__(self): self.n = 0
    def register(self, *a): pass
    def seen(self, k): self.n += 1


class SilentClient:
    """Delivers one update, then blocks forever like a gNMI stream whose backend restarted; close() releases it."""
    instances = []

    def __init__(self):
        self.closed = threading.Event()
        SilentClient.instances.append(self)

    class _Ch:
        def __init__(self, ev): self.ev = ev
        def close(self): self.ev.set()

    @property
    def channel(self): return self._Ch(self.closed)

    def __enter__(self): return self
    def __exit__(self, *a): return False

    def subscribe2(self, subscribe=None):
        if len(SilentClient.instances) == 1:
            yield {"update": {"update": [{"path": "p", "val": 1}]}}
            self.closed.wait(20)
            raise ConnectionError("channel closed")
        yield {"update": {"update": [{"path": "p", "val": 2}]}}
        self.closed.wait(20)


def test_silent_stream_is_closed_and_reconnected():
    SilentClient.instances.clear()
    f = L.TelemetryFeed("h", "u", "p", ["p"], Reg(), interval_s=1, client_factory=SilentClient)
    f.SILENCE_MIN_S, f.SILENCE_FACTOR = 1, 1
    f.start()
    deadline = time.time() + 15
    while time.time() < deadline and len(SilentClient.instances) < 2:
        time.sleep(0.2)
    f.stop()
    assert len(SilentClient.instances) >= 2          # the dead stream was dropped and a new one opened, without any exception from the switch
    assert f.latest["p"]["value"] in (1, 2)
