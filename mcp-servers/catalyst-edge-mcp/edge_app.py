"""Edge gateway entry point: `uvicorn edge_app:build_app --factory` (the command line cannot change on the live box).

This module is deliberately tiny so importing it costs milliseconds. The real application (TLS front door, device sign-in,
role-aware Edge page, health, reverse proxy to the HUD) lives in `edge_app_main`; see `edge_boot` for how the process starts
answering at once (a "NetClaw is starting" page) while the real app is imported and built in a background thread.

* `build_app()` with no argument (what uvicorn does): returns the instant `edge_boot.BootApp` wrapper.
* `build_app(rt)` with a Runtime (tests, embedding): builds and returns the real app immediately, exactly as before.
* every other name (`public_name`, `NameRedirect`, `COOKIE`, `PAGE`, ...) is resolved lazily from `edge_app_main`, so
  `import edge_app; edge_app.X` and `from edge_app import X` keep working.
"""
from __future__ import annotations
import os as _os, sys as _sys, time as _time
# New modules delivered by the code overlay live in <data>/overlay (owned by the app user); overlay modules win (they are readable by the app user; copies placed in the image dir are not).
_ov = _os.path.join(_os.environ.get('NETCLAW_EDGE_DATA', '/var/lib/netclaw'), 'overlay')
if _os.path.isdir(_ov) and _ov not in _sys.path:
    _sys.path.insert(0, _ov)
import edge_boot

_ATTEMPTS = {"n": 0}


def _delay_slice(env, parts=3):
    try:
        return max(0.0, float(env.get("NETCLAW_EDGE_BOOT_DELAY_S", "0") or 0)) / parts
    except ValueError:
        return 0.0


def _default_builder(progress):
    """Runs in the boot thread: import the heavy modules, create the Runtime, build the real app. Reports each step."""
    env = _os.environ
    d = _delay_slice(env)
    _ATTEMPTS["n"] += 1
    progress("imports", "running")
    _time.sleep(d)
    import edge_app_main
    try:
        import card_ext, hud_page   # noqa: F401 - warm the dashboard modules now so the first page load is quick
        card_ext.registry()
    except Exception as exc:   # noqa: BLE001 - a broken card module is reported by the page, it must not stop the app
        print(f"edge boot: dashboard warm-up skipped: {type(exc).__name__}", flush=True)
    progress("imports", "ok")
    progress("runtime", "running")
    _time.sleep(d)
    try:
        fail_n = int(env.get("NETCLAW_EDGE_BOOT_FAIL_N", "0") or 0)
    except ValueError:
        fail_n = 0
    if _ATTEMPTS["n"] <= fail_n:
        raise RuntimeError("simulated start-up failure (NETCLAW_EDGE_BOOT_FAIL_N) password=hunter2")
    rt = edge_app_main.Runtime()
    progress("runtime", "ok")
    progress("routes", "running")
    _time.sleep(d)
    app = edge_app_main.build_app(rt)
    progress("routes", "ok")
    return app


def build_app(rt=None):
    if rt is not None:
        import edge_app_main
        return edge_app_main.build_app(rt)
    return edge_boot.BootApp(_default_builder)


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    import edge_app_main
    try:
        return getattr(edge_app_main, name)
    except AttributeError:
        raise AttributeError(f"module 'edge_app' has no attribute {name!r}") from None


app = None  # created by uvicorn factory: `uvicorn edge_app:build_app --factory`
