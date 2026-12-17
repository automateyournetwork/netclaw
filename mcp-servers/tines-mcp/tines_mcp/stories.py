"""Story export handling: summaries, secret-safe exports, and putting secrets back before an import.

An exported story carries the options of every action. Some of them are secrets typed into the story
itself (a webhook's secret, a literal password in an HTTP action). Exports given to the model have
those values replaced by "<redacted:tines>"; references such as <<CREDENTIAL.name>> are kept, because
they name a credential and do not contain it.

When the model sends an edited export back (tines_replace_story), every "<redacted:tines>" is put back
from the story's current export, matched by action guid and option path. A placeholder that cannot be
matched (a new action, a renamed option) is refused: nothing is imported with a placeholder in it.
"""
import copy
import json
import re

from ._compat import is_secret

PLACEHOLDER = "<redacted:tines>"
_REFERENCE = re.compile(r"^\s*<<\s*(CREDENTIAL|RESOURCE)\.[A-Za-z0-9_.\-\[\]'\"]+\s*>>\s*$")
WEBHOOK = "Agents::WebhookAgent"


def _secret_value(key, value):
    if not isinstance(value, str) or value in ("", PLACEHOLDER):
        return False
    if _REFERENCE.match(value):
        return False
    return is_secret(key)


def _walk(obj, fn, path=()):
    """Call fn(path, key, value) on every dict entry; replace the value with what fn returns."""
    if isinstance(obj, dict):
        for key in list(obj):
            obj[key] = fn(path + (key,), key, obj[key])
            _walk(obj[key], fn, path + (key,))
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _walk(item, fn, path + (i,))


def redact_export(data):
    """A copy of an export with secret option values replaced, plus how many were replaced."""
    out = copy.deepcopy(data)
    count = 0

    def fn(_path, key, value):
        nonlocal count
        if _secret_value(key, value):
            count += 1
            return PLACEHOLDER
        return value

    for agent in out.get("agents") or []:
        _walk(agent.get("options") or {}, fn)
    return out, count


def _options_by_guid(export):
    return {a.get("guid"): a.get("options") or {} for a in export.get("agents") or [] if a.get("guid")}


def _get(obj, path):
    for part in path:
        if isinstance(obj, dict) and part in obj:
            obj = obj[part]
        elif isinstance(obj, list) and isinstance(part, int) and part < len(obj):
            obj = obj[part]
        else:
            return None
    return obj


def restore_secrets(data, current):
    """A copy of data with every placeholder filled from current (the story's real export).
    Raises ValueError naming the first placeholder that has no original."""
    out = copy.deepcopy(data)
    originals = _options_by_guid(current or {})
    missing = []
    for agent in out.get("agents") or []:
        source = originals.get(agent.get("guid"))

        def fn(path, _key, value, source=source, agent=agent):
            if value != PLACEHOLDER:
                return value
            original = _get(source, path) if source is not None else None
            if not isinstance(original, str) or original == PLACEHOLDER:
                missing.append(f"{agent.get('name') or agent.get('guid')}: options.{'.'.join(map(str, path))}")
                return value
            return original

        _walk(agent.get("options") or {}, fn)
    if missing:
        raise ValueError("these options still hold the redaction placeholder and have no original to restore; "
                         "set them to a <<CREDENTIAL.name>> reference instead: " + "; ".join(missing[:10]))
    if PLACEHOLDER in json.dumps(out):
        raise ValueError("the story still holds the redaction placeholder outside action options")
    return out


def summary(export):
    """Actions, links and entry points of an export, without any option values."""
    agents = export.get("agents") or []
    actions = [{"index": i, "name": a.get("name"), "type": (a.get("type") or "").replace("Agents::", ""),
                "guid": a.get("guid"), "disabled": bool(a.get("disabled"))} for i, a in enumerate(agents)]
    links = [{"from": agents[l["source"]].get("name") if l.get("source", -1) < len(agents) else l.get("source"),
              "to": agents[l["receiver"]].get("name") if l.get("receiver", -1) < len(agents) else l.get("receiver")}
             for l in export.get("links") or [] if isinstance(l, dict)]
    return {"name": export.get("name"), "description": export.get("description"),
            "actions": actions, "links": links, "webhooks": [a["name"] for a in actions if a["type"] == "WebhookAgent"],
            "action_count": len(actions)}


def check_export(data):
    """Basic shape checks before an import; the server does the full validation."""
    if not isinstance(data, dict):
        raise ValueError("story must be a JSON object in Tines export format")
    agents = data.get("agents")
    if not isinstance(agents, list) or not agents:
        raise ValueError("story.agents must be a non-empty list of actions")
    for i, a in enumerate(agents):
        if not isinstance(a, dict) or not str(a.get("type", "")).startswith("Agents::"):
            raise ValueError(f"story.agents[{i}] needs a type such as Agents::HTTPRequestAgent")
    for i, link in enumerate(data.get("links") or []):
        if not (isinstance(link, dict) and isinstance(link.get("source"), int) and isinstance(link.get("receiver"), int)
                and 0 <= link["source"] < len(agents) and 0 <= link["receiver"] < len(agents)):
            raise ValueError(f"story.links[{i}] must have source and receiver indexes into story.agents")
    return data


def diff(current, new):
    """What an import would change, by action guid: added, removed, changed (option keys only)."""
    old = {a.get("guid"): a for a in (current or {}).get("agents") or []}
    cur = {a.get("guid"): a for a in (new or {}).get("agents") or []}
    changed = []
    for guid in old.keys() & cur.keys():
        a, b = old[guid], cur[guid]
        keys = sorted(k for k in set(a.get("options") or {}) | set(b.get("options") or {})
                      if (a.get("options") or {}).get(k) != (b.get("options") or {}).get(k))
        fields = [f for f in ("name", "type", "disabled", "description") if a.get(f) != b.get(f)]
        if keys or fields:
            changed.append({"action": b.get("name"), "guid": guid, "fields": fields, "options": keys})
    return {"added": [cur[g].get("name") for g in cur.keys() - old.keys()],
            "removed": [old[g].get("name") for g in old.keys() - cur.keys()],
            "changed": changed,
            "links_before": len((current or {}).get("links") or []), "links_after": len((new or {}).get("links") or [])}


def webhooks(export):
    """(name, path, secret) of every webhook action in a raw export."""
    out = []
    for a in export.get("agents") or []:
        if a.get("type") == WEBHOOK:
            o = a.get("options") or {}
            out.append({"name": a.get("name"), "guid": a.get("guid"), "path": o.get("path"), "secret": o.get("secret"),
                        "disabled": bool(a.get("disabled"))})
    return out
