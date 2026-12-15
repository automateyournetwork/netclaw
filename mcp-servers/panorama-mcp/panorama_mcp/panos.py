"""Read-only client for the Panorama XML API (/api/).

Read-only by construction: the only method that touches the network is `_send`, which issues a GET,
and only after guard.check() has passed the parameters (op show/test, config get/show, log). There
is no code path that sends POST, commit, import, export, user-id or a config write. The API key
travels in the X-PAN-KEY header, so it never appears in a URL or in Panorama's web server log.

A 403 (bad, expired or revoked key) is never retried: the server stops calling that target until
it restarts. One client per target (see settings.py), each with its own pacing and its own key.

    root = get_client().op("<show><system><info/></system></show>")
    rows = get_client().logs("traffic", "( addr.src in 192.0.2.1 )", nlogs=20)
"""
import threading
import time
from xml.sax.saxutils import escape

import requests
from defusedxml import ElementTree as DET

from ._compat import UpstreamError

from . import guard
from .settings import TARGETS, get_settings, verify

RETRIES = 2          # for 429 / 503 / "server busy"
BACKOFF = 2.0        # seconds, doubled each retry
CONNECT_TIMEOUT = 10
LOG_POLL = 1.0       # seconds between log job polls


class PanError(UpstreamError):
    pass


def _msg(root):
    """The text of a PAN-OS error response."""
    if root is None:
        return ""
    parts = [t.strip() for t in root.itertext() if t and t.strip()]
    return " ".join(parts)[:400]


def to_dict(elem):
    """Element -> plain Python: text for a leaf, dict for a node (@attrs, repeated children as lists)."""
    children = list(elem)
    if not children and not elem.attrib:
        return (elem.text or "").strip()
    out = {f"@{k}": v for k, v in elem.attrib.items()}
    for child in children:
        val = to_dict(child)
        if child.tag in out:
            if not isinstance(out[child.tag], list):
                out[child.tag] = [out[child.tag]]
            out[child.tag].append(val)
        else:
            out[child.tag] = val
    text = (elem.text or "").strip()
    if text:
        out["#text"] = text
    return out


def as_list(v):
    if v is None or v == "":
        return []
    return v if isinstance(v, list) else [v]


def members(v):
    """<member> lists as a list of strings, whatever shape they parsed to."""
    if isinstance(v, dict):
        v = v.get("member", [])
    return [m if isinstance(m, str) else (m.get("#text") or "") for m in as_list(v)]


def xml_cmd(*words, leaf=None):
    """<w1><w2>...</w2></w1>, optionally with text in the innermost element; values are escaped."""
    inner = escape(str(leaf)) if leaf is not None else ""
    out = f"<{words[-1]}>{inner}</{words[-1]}>" if leaf is not None else f"<{words[-1]}/>"
    for w in reversed(words[:-1]):
        out = f"<{w}>{out}</{w}>"
    return out


class Panorama:
    def __init__(self, host, api_key, verify=True, timeout=60, log_timeout=120, rate=2.0, concurrency=2,
                 session=None, sleep=time.sleep, clock=time.monotonic, report_timeout=300, name="default"):
        self.name = name
        if not host or not api_key:
            raise PanError(f"Panorama target '{name}' is not configured: it needs host and api_key (PANORAMA_HOST and "
                           "PANORAMA_API_KEY; run python3 mcp-servers/panorama-mcp/keygen.py)", 503)
        self.base = (host if host.startswith("http") else "https://" + host).rstrip("/")
        self.timeout, self.log_timeout, self.report_timeout = timeout, log_timeout, report_timeout
        self.s = session or requests.Session()
        self.s.verify = verify
        self.s.headers.update({"X-PAN-KEY": api_key, "Accept": "application/xml"})
        self._interval = 1.0 / rate if rate > 0 else 0
        self._slots = threading.BoundedSemaphore(max(1, concurrency))
        self._pace_lock = threading.Lock()
        self._log_lock = threading.Lock()   # one log query at a time
        self._report_lock = threading.Lock()   # one report job at a time
        self._next = 0.0
        self._sleep, self._clock = sleep, clock
        self._rejected = None
        self.calls = 0

    def _pace(self):
        with self._pace_lock:
            now = self._clock()
            wait = self._next - now
            self._next = max(now, self._next) + self._interval
        if wait > 0:
            self._sleep(wait)

    def _send(self, params, timeout=None):
        problem = guard.check(params)
        if problem:
            raise PanError(f"refused before sending: {problem}", 400)
        if self._rejected:
            raise PanError(self._rejected, 503)
        for attempt in range(RETRIES + 1):
            with self._slots:
                self._pace()
                try:
                    self.calls += 1
                    r = self.s.get(self.base + "/api/", params=params, timeout=(CONNECT_TIMEOUT, timeout or self.timeout),
                                   allow_redirects=False)
                except requests.RequestException as e:
                    raise PanError(f"cannot reach Panorama: {type(e).__name__}", 504) from None
            if r.status_code in (429, 503) and attempt < RETRIES:
                self._sleep(BACKOFF * 2 ** attempt)
                continue
            break
        try:
            root = DET.fromstring(r.content) if r.content else None
        except Exception:
            root = None
        if (r.status_code == 403 or (root is not None and root.get("code") == "403")) and \
                "not authorized for user role" in _msg(root):
            # The key is fine; the admin role lacks this XML API permission. Not fatal for other types.
            raise PanError(f"Panorama: {_msg(root).replace('API Error: ', '').rstrip('.')}. The account's admin role needs this "
                           "XML API permission (Panorama > Admin Roles > XML API).", 403)
        if r.status_code == 403 or (root is not None and root.get("code") == "403"):
            self._rejected = ("Panorama rejected the API key (403); not retrying until the service restarts. "
                              "The key may be revoked or the account's password changed: rerun mcp-servers/panorama-mcp/keygen.py.")
            raise PanError(self._rejected, 503)
        if not 200 <= r.status_code < 300:
            raise PanError(f"Panorama HTTP {r.status_code}: {_msg(root) or r.reason}", 502)
        if root is None or root.tag != "response":
            raise PanError("Panorama returned something other than an XML API response", 502)
        if root.get("status") != "success":
            msg = _msg(root)
            status = 404 if "No such node" in msg or "not present" in msg else 400
            raise PanError(f"Panorama error: {msg}", status)
        return root

    def op(self, cmd, target=None):
        """The <result> element of an operational command (show/test only)."""
        params = {"type": "op", "cmd": cmd}
        if target:
            params["target"] = target
        root = self._send(params)
        res = root.find("result")
        return res if res is not None else root

    def config(self, xpath, action="get"):
        """The <result> element of a config get (candidate) or show (running)."""
        root = self._send({"type": "config", "action": action, "xpath": xpath})
        res = root.find("result")
        return res if res is not None else root

    def logs(self, log_type, query="", nlogs=50):
        """Log entries (as dicts) matching a PAN-OS log query, newest first."""
        with self._log_lock:
            params = {"type": "log", "log-type": log_type, "nlogs": int(nlogs)}
            if query:
                params["query"] = query
            started = self._clock()
            root = self._send(params)
            job = (root.findtext("result/job") or "").strip()
            if not job:
                raise PanError(f"Panorama didn't start a log query: {_msg(root)}", 502)
            while True:
                res = self._send({"type": "log", "action": "get", "job-id": job}, timeout=self.timeout)
                status = (res.findtext("result/job/status") or "").strip()
                if status == "FIN":
                    logs = res.find("result/log/logs")
                    entries = [] if logs is None else [to_dict(e) for e in logs.findall("entry")]
                    return entries, {"job": job, "seconds": round(self._clock() - started, 1)}
                if self._clock() - started > self.log_timeout:
                    raise PanError(f"log query {job} didn't finish in {self.log_timeout} s; narrow the filter or time range", 504)
                self._sleep(LOG_POLL)

    def report(self, reportname, period=None, start=None, end=None, topn=10, query=None):
        """(<report> element, meta) for a predefined dynamic report, run as a job and collected when FIN.

        query, when given, scopes the report to a set of firewalls. It must be a serial-equality query
        that guard.check accepts (the server builds it; see tools._group_query); Panorama ANDs it with
        the report's own filter, so the result covers only those firewalls' logs."""
        with self._report_lock:
            params = {"type": "report", "reporttype": "dynamic", "reportname": reportname, "topn": int(topn),
                      "async": "yes"}
            if query:
                params["query"] = query
            if start or end:
                params.update(starttime=start, endtime=end)
            else:
                params["period"] = period
            started = self._clock()
            root = self._send(params)
            job = (root.findtext("result/job") or "").strip()
            if not job:
                raise PanError(f"Panorama didn't start the report: {_msg(root)}", 502)
            while True:
                res = self._send({"type": "report", "action": "get", "job-id": job}, timeout=self.timeout)
                status = (res.findtext("result/job/status") or "").strip()
                rep = res.find("result/report")
                if status == "FIN" and rep is not None:
                    return rep, {"job": job, "seconds": round(self._clock() - started, 1)}
                if self._clock() - started > self.report_timeout:
                    raise PanError(f"report job {job} didn't finish in {self.report_timeout} s; try a shorter period", 504)
                self._sleep(LOG_POLL)


def for_target(target, session=None):
    """The client of one target (a dict from settings.TARGETS)."""
    s = get_settings()
    return Panorama(str(target.get("host") or ""), target.get("api_key") or "", verify(target), s.pan_timeout,
                    s.pan_log_timeout, s.pan_rate, s.pan_concurrency, session=session,
                    report_timeout=s.pan_report_timeout, name=target.get("name", "default"))


_clients = {}
_client_lock = threading.Lock()


def get_client():
    """The Panorama client."""
    name = TARGETS.current_key()
    with _client_lock:
        if name not in _clients:
            _clients[name] = for_target(TARGETS.resolve(name))
        return _clients[name]


def reset_client(client=None, name="default"):
    """For tests: replace (or drop) the shared clients."""
    with _client_lock:
        _clients.clear()
        if client is not None:
            _clients[name] = client
