"""Client for the Tines REST API, limited to the routes listed in ROUTES.

Every request names a route key; the method and path come from ROUTES, never from the caller, and the
tenant URL is fixed when the client is built. Redirects are never followed (a redirect would carry the
API key to another host). Routes are grouped by what they do:

    read   always allowed
    write  only with TINES_ALLOW_WRITES=true (create, import, update a story)
    run    only with TINES_ALLOW_RUN=true (post to a story's webhook, re-emit an event)

The Tines API has no endpoint that runs a story or an action: a story runs when its webhook action
receives a request, so that is how tines_run_story runs one. POST /stories/{id}/disable is not used
because it skips change-control approval; disabling goes through the normal update.

There is deliberately no route that deletes a story, an action, a credential or a resource, and no
route that reads or changes credentials or resources at all.

    c = get_client(); c.call("stories.list", query={"team_id": 1})
"""
import re
import threading
from urllib.parse import quote

import requests

from ._compat import UpstreamError, redact
from .settings import TARGETS, get_settings

CONNECT_TIMEOUT = 10
USER_AGENT = "netclaw-tines-mcp"


class TinesError(UpstreamError):
    """A Tines request failed; the message says what to check."""


class NotAllowed(TinesError):
    def __init__(self, message):
        super().__init__(message, status=403)


# key -> (kind, method, path template). {name} placeholders are filled with IDs checked by _segment.
ROUTES = {
    "teams.list":        ("read", "GET", "/api/v1/teams"),
    "folders.list":      ("read", "GET", "/api/v1/folders"),
    "stories.list":      ("read", "GET", "/api/v1/stories"),
    "stories.get":       ("read", "GET", "/api/v1/stories/{story_id}"),
    "stories.export":    ("read", "GET", "/api/v1/stories/{story_id}/export"),
    "stories.runs":      ("read", "GET", "/api/v1/stories/{story_id}/runs"),
    "stories.run":       ("read", "GET", "/api/v1/stories/{story_id}/runs/{run_guid}"),
    "stories.run_summary": ("read", "GET", "/api/v1/stories/{story_id}/runs/{run_guid}/summary"),
    "actions.list":      ("read", "GET", "/api/v1/actions"),
    "actions.get":       ("read", "GET", "/api/v1/actions/{action_id}"),
    "events.get":        ("read", "GET", "/api/v1/events/{event_id}"),
    "stories.create":    ("write", "POST", "/api/v1/stories"),
    "stories.import":    ("write", "POST", "/api/v1/stories/import"),
    "stories.update":    ("write", "PUT", "/api/v1/stories/{story_id}"),
    "webhook.secret":    ("run", "POST", "/webhook/{path}/{secret}"),
    "webhook.key":       ("run", "POST", "/webhook/{path}"),
    "events.reemit":     ("run", "POST", "/api/v1/events/{event_id}/reemit"),
}

_ID = re.compile(r"^[0-9]{1,18}$")
_GUID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_HOOK = re.compile(r"^[A-Za-z0-9._~-]{1,200}$")


def _segment(name, value):
    value = str(value)
    pattern = {"path": _HOOK, "secret": _HOOK, "run_guid": _GUID}.get(name, _ID)
    if not pattern.match(value):
        raise ValueError(f"{name} is not a valid Tines identifier")
    return quote(value, safe="")


class Tines:
    def __init__(self, target=None, settings=None, session=None):
        self.settings = s = settings or get_settings()
        t = target if target is not None else TARGETS.current()
        self.url = t.get("url") or ""
        if not (self.url and t.get("token")):
            raise TinesError("Tines needs TINES_TENANT and TINES_API_TOKEN", 503)
        self.host = self.url.split("/")[2]
        self.timeout = (CONNECT_TIMEOUT, s.timeout)
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json",
                                     "Authorization": f"Bearer {t['token']}"})
        self.calls = 0
        self._lock = threading.Lock()

    def _allowed(self, kind):
        if kind == "write" and not self.settings.allow_writes:
            raise NotAllowed("writes are switched off: set TINES_ALLOW_WRITES=true to create, import or update stories")
        if kind == "run" and not self.settings.allow_run:
            raise NotAllowed("running stories is switched off: set TINES_ALLOW_RUN=true")

    def path(self, route, **ids):
        kind, method, template = ROUTES[route]
        return kind, method, re.sub(r"\{(\w+)\}", lambda m: _segment(m.group(1), ids[m.group(1)]), template)

    def call(self, route, query=None, body=None, raw=False, **ids):
        """One request on a listed route. Returns the decoded JSON (or text). Secret-named fields are
        redacted unless raw=True, which story export (for the secret round trip in stories.py) uses."""
        kind, method, path = self.path(route, **ids)
        self._allowed(kind)
        headers = {}
        if route == "webhook.secret":
            headers["Authorization"] = None   # removes the session header: this webhook is authenticated by its secret
        with self._lock:
            self.calls += 1
        try:
            resp = self.session.request(method, self.url + path, params=query or None, json=body,
                                        timeout=self.timeout, allow_redirects=False, headers=headers or None)
        except requests.exceptions.SSLError:
            raise TinesError(f"TLS verification of {self.host} failed") from None
        except requests.exceptions.RequestException as e:
            raise TinesError(f"cannot reach {self.host}: {type(e).__name__}") from None
        return self._answer(route, resp, raw)

    def _answer(self, route, resp, raw):
        status = resp.status_code
        if 300 <= status < 400:
            raise TinesError(f"Tines answered {route} with a redirect ({status}); check TINES_TENANT")
        if status == 401:
            raise TinesError("Tines refused the API key (401): check TINES_API_TOKEN", 401)
        if status == 403:
            raise TinesError(f"the API key may not do {route} (403): check the key's team role", 403)
        if status == 404:
            raise TinesError(f"not found ({route}): check the ID; Tines also answers 404 when the API key "
                             "has no access to it", 404)
        if status == 429:
            raise TinesError(f"Tines rate limit reached (429); retry after {resp.headers.get('Retry-After', 'a minute')} s", 429)
        if status >= 400:
            raise TinesError(f"Tines refused {route} ({status}): {_reason(resp)}", status)
        if not resp.content:
            return {}
        try:
            data = resp.json()
        except ValueError:
            data = {"text": resp.text[:2000]}
        return data if raw else redact(data, not_secret=NOT_SECRET)


# Field names that look secret by name but are needed and harmless (identifiers, flags, counts).
NOT_SECRET = {"send_to_story_skill_use_requires_confirmation", "token_count", "keep_events_for"}


def _reason(resp):
    """The error text Tines gave, short and without echoing request bodies."""
    try:
        data = resp.json()
    except ValueError:
        return "no details"
    if isinstance(data, dict):
        for key in ("error", "errors", "message"):
            if data.get(key):
                text = data[key]
                return (text if isinstance(text, str) else str(text))[:300]
    return "no details"


_client = None
_client_lock = threading.Lock()


def get_client():
    global _client
    with _client_lock:
        if _client is None:
            _client = Tines()
        return _client


def reset_client(client=None):
    """Drop the shared client (or install one, for tests)."""
    global _client
    with _client_lock:
        _client = client
