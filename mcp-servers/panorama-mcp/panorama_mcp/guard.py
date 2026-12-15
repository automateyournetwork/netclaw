"""What the server may send to Panorama, checked before anything leaves the server.

The PAN-OS XML API takes everything as parameters on /api/: type=op (operational commands, some of
which change things: request, clear, set, delete, debug), type=config (get/show read; set, edit,
delete, move, rename, clone, override write), commit, import, export, user-id, keygen, report and
log. This module allows only:

- type=op whose command is <show>... under an allow-listed first word, or <test><security-policy-match>
  / <test><nat-policy-match>. Admins, users, credentials, certificates, keys, licences, GlobalProtect
  and the running config are refused anywhere in the command.
- type=config with action=get or show, for an xpath under a rulebase, address, address-group,
  service, service-group, application group or filter, tag, zone or external list, and never one
  that touches admin accounts, keys, certificates, authentication or SNMP.
- type=log for traffic, threat, url, system and config logs (nlogs <= 500), and action=get of the
  job that query started.
- type=report with reporttype=dynamic for an allow-listed predefined "top" report (never
  custom-dynamic-report, which takes free XML), a named period or a start/end time, topn <= 50 and
  async=yes; and action=get of the job it started. Reports only read the logs Panorama already holds.

Every other type (commit, import, export, user-id, keygen, ...) is refused. check() returns
a reason string to refuse, or None.

redact(obj): fields with secret-looking names are replaced, at any depth. Two lists apply: this
server's own PAN-OS words (SECRET_KEYS, matched anywhere in the field name, e.g. phash, pre-shared,
key-value) and the shared list (_compat: password, secret, community, PSK,
token, credential, ...key).
"""
import re

from defusedxml import ElementTree as DET

from . import _compat as egress

MAX_LOGS = 500
LOG_TYPES = ("traffic", "threat", "url", "system", "config")
PARAMS = {"type", "cmd", "action", "xpath", "log-type", "nlogs", "query", "job-id", "target", "dir", "skip",
          "reporttype", "reportname", "period", "starttime", "endtime", "topn", "async"}
LOG_PARAMS = {"type", "log-type", "nlogs", "query", "dir", "skip"}
MAX_TOP = 50
# Predefined dynamic ("top") reports that may be run (names as on PAN-OS 11.1).
REPORT_NAMES = {
    "top-applications-summary", "top-application-categories-summary", "top-application-risk-summary",
    "top-src-summary", "top-dst-summary", "top-src-countries-summary", "top-dst-countries-summary",
    "top-rule-summary", "top-ingress-zones-summary", "top-egress-zones-summary",
    "top-threats-type-summary", "top-attackers-summary", "top-victims-summary", "top-vulnerabilities-summary",
    "top-spyware-threats-summary", "top-viruses-summary", "top-url-summary", "top-blocked-url-summary",
}
REPORT_PERIODS = {
    "last-15-minutes", "last-hour", "last-6-hrs", "last-12-hrs", "last-24-hrs", "last-calendar-day", "last-7-days",
    "last-7-calendar-days", "last-calendar-week", "last-30-days", "last-30-calendar-days", "last-calendar-month",
    "last-60-days", "last-90-days",
}
REPORT_TIME = re.compile(r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}$")
# A report may be scoped to a device group, but only through a query the server builds itself from
# resolved firewall serials: one or more (serial eq '<digits>') clauses joined by ' or '. Nothing else
# (no device_name, no free text, no other operators) is accepted, so there is no query-injection surface.
REPORT_QUERY = re.compile(r"^\(serial eq '\d{1,16}'\)( or \(serial eq '\d{1,16}'\))*$")

# First word after <show> that may be sent (Panorama and, with target=, a managed firewall).
SHOW_ALLOW = {
    "system", "devices", "devicegroups", "templates", "template-stack", "high-availability", "jobs",
    "interface", "routing", "arp", "session", "vpn", "counter", "clock", "log-collector",
    "log-collector-group", "panorama-status", "ntp", "lldp", "mac", "zone-protection", "running",
    "advanced-routing", "dhcp", "dns-proxy", "neighbor", "chassis-ready", "operational-mode", "dg-hierarchy",
}
TEST_ALLOW = {"security-policy-match", "nat-policy-match"}
# Element names refused anywhere in an op command.
OP_DENY_TAGS = {
    "config", "admins", "admin", "user", "users", "local-user-database", "credential", "credentials",
    "certificate", "certificates", "ssl", "ssl-decrypt", "key", "keys", "private-key", "password",
    "secret", "license", "globalprotect", "global-protect-gateway", "global-protect-portal", "authentication",
    "auth", "api-key", "master-key", "tech-support", "user-id", "user-ids", "ip-user-mapping",
}
# running-config style words under "show running" that dump more than policy.
RUNNING_ALLOW = {"security-policy", "nat-policy", "pbf-policy", "decryption-policy", "application-override-policy",
                 "qos-policy", "tunnel-inspect-policy", "routing"}

XPATH_ALLOW = re.compile(
    r"/(pre-rulebase|post-rulebase|rulebase|address|address-group|service|service-group|application-group"
    r"|application-filter|tag|zone|external-list)(/|\[|$)"
    # one whole device group (its rules and objects) in a single read; secret-named fields are redacted
    r"|^/config/devices/entry\[@name='localhost\.localdomain'\]/device-group/entry\[@name='[^'\[\]]{1,127}'\]$")
XPATH_DENY = re.compile(
    r"mgt-config|private-key|certificate|ssl-tls|ssl-decrypt|authentication|ldap|radius|tacacs|saml|kerberos"
    r"|password|passwd|phash|secret|psk|pre-shared|snmp|api-key|master-key|local-user|credential"
    r"|\.\.|//|\||\*|\b(ancestor|parent|following|preceding|descendant|self)\b|name\(|text\(", re.I)
XPATH_SHAPE = re.compile(r"^/config(/[A-Za-z0-9_.-]+(\[@name='[^'\[\]]{1,127}'\])?)+$")
TARGET = re.compile(r"^[0-9A-Za-z]{6,20}$")


def _path(elem):
    """Element names from the root down the first-child chain: <show><system><info/></system></show> -> [show, system, info]."""
    out = []
    while elem is not None:
        out.append(elem.tag)
        children = list(elem)
        elem = children[0] if children else None
    return out


def check_op(cmd):
    if not cmd or len(cmd) > 4000:
        return "missing or oversized command"
    try:
        root = DET.fromstring(cmd)
    except Exception:
        return "the command isn't well-formed XML"
    tags = [e.tag.lower() for e in root.iter()]
    bad = sorted(set(tags) & OP_DENY_TAGS)
    if bad:
        return f"refused: the command touches {', '.join(bad)}"
    path = [p.lower() for p in _path(root)]
    if path[0] == "show" and any(len(list(e)) > 1 for e in root.iter()):
        return "refused: a show command is a single path (one element at each level)"
    if path[0] == "test" and len(root) == 1 and any(len(list(c)) for c in root[0]):
        return "refused: test command values must be plain text"
    if path[0] == "show":
        if len(path) < 2 or path[1] not in SHOW_ALLOW:
            return f"refused: 'show {path[1] if len(path) > 1 else ''}' isn't on the allow list"
        if path[1] == "running" and (len(path) < 3 or path[2] not in RUNNING_ALLOW):
            return "refused: only policy and routing views of 'show running' are allowed"
        if path[1] == "system" and len(path) > 2 and path[2] not in ("info", "resources", "disk-space", "environmentals", "software"):
            return f"refused: 'show system {path[2]}' isn't on the allow list"
        return None
    if path[0] == "test":
        if len(root) != 1 or root[0].tag.lower() not in TEST_ALLOW:
            return "refused: only 'test security-policy-match' and 'test nat-policy-match' are allowed"
        return None
    return f"refused: '{path[0]}' commands can change things; only show and test are allowed"


def check_xpath(xpath):
    if not xpath or len(xpath) > 600:
        return "missing or oversized xpath"
    # Names inside [@name='...'] are data (a rule may be called "self-service"); check the path around them.
    if XPATH_DENY.search(re.sub(r"\[@name='[^'\[\]]*'\]", "[]", xpath)):
        return "refused: the xpath touches accounts, keys, certificates, authentication or uses a wildcard axis"
    if not XPATH_SHAPE.match(xpath):
        return "refused: use a plain /config/... path with [@name='...'] selectors only"
    if not XPATH_ALLOW.search(xpath):
        return "refused: only rulebases, address/service objects and groups, tags, zones and external lists are readable"
    return None


def check(params):
    """Reason to refuse an /api/ request with these parameters, or None."""
    extra = set(params) - PARAMS
    if extra:
        return f"refused: parameter(s) {', '.join(sorted(extra))} not allowed"
    kind = params.get("type")
    target = params.get("target")
    if target is not None and not TARGET.match(str(target)):
        return "refused: target must be a firewall serial number"
    if kind == "op":
        if set(params) - {"type", "cmd", "target"}:
            return "refused: op takes only cmd and target"
        return check_op(params.get("cmd"))
    if kind == "config":
        if params.get("action") not in ("get", "show"):
            return f"refused: config action '{params.get('action')}' writes; only get and show are allowed"
        if set(params) - {"type", "action", "xpath"}:
            return "refused: config get takes only xpath"
        return check_xpath(params.get("xpath"))
    if kind == "log":
        if params.get("action") == "get":
            if set(params) - {"type", "action", "job-id"} or not re.fullmatch(r"\d{1,10}", str(params.get("job-id", ""))):
                return "refused: log action=get takes only a numeric job-id"
            return None
        if "action" in params:
            return f"refused: log action '{params['action']}' isn't allowed"
        if params.get("log-type") not in LOG_TYPES:
            return f"refused: log-type must be one of {', '.join(LOG_TYPES)}"
        try:
            n = int(params.get("nlogs", 20))
        except (TypeError, ValueError):
            return "refused: nlogs must be a number"
        if not 1 <= n <= MAX_LOGS:
            return f"refused: nlogs must be 1..{MAX_LOGS}"
        if len(str(params.get("query", ""))) > 1500:
            return "refused: query too long"
        if params.get("dir") not in (None, "backward", "forward"):
            return "refused: dir must be backward or forward"
        if set(params) - LOG_PARAMS:
            return "refused: unexpected parameter for a log query"
        return None
    if kind == "report":
        return check_report(params)
    return f"refused: request type '{kind}' isn't allowed (only op show/test, config get/show, log and report)"


def check_report(params):
    """Reason to refuse a type=report request, or None."""
    if params.get("action") == "get":
        if set(params) - {"type", "action", "job-id"} or not re.fullmatch(r"\d{1,10}", str(params.get("job-id", ""))):
            return "refused: report action=get takes only a numeric job-id"
        return None
    if "action" in params:
        return f"refused: report action '{params['action']}' isn't allowed"
    if set(params) - {"type", "reporttype", "reportname", "period", "starttime", "endtime", "topn", "async", "query"}:
        return "refused: unexpected parameter for a report"
    if "query" in params and not REPORT_QUERY.match(str(params.get("query", ""))):
        return "refused: a report query may only be (serial eq '<digits>') clauses joined by ' or '"
    if params.get("reporttype") != "dynamic":
        return "refused: only predefined dynamic (top) reports are allowed"
    if params.get("reportname") not in REPORT_NAMES:
        return "refused: report name isn't on the allow list"
    if params.get("async") != "yes":
        return "refused: reports must run as a job (async=yes)"
    timed = "starttime" in params or "endtime" in params
    if timed:
        if "period" in params:
            return "refused: give a period or a start and end time, not both"
        if not (REPORT_TIME.match(str(params.get("starttime", ""))) and REPORT_TIME.match(str(params.get("endtime", "")))):
            return "refused: starttime and endtime must both be YYYY/MM/DD HH:MM:SS"
    elif params.get("period") not in REPORT_PERIODS:
        return "refused: period isn't one of the named report periods"
    try:
        n = int(params.get("topn", 10))
    except (TypeError, ValueError):
        return "refused: topn must be a number"
    if not 1 <= n <= MAX_TOP:
        return f"refused: topn must be 1..{MAX_TOP}"
    return None


REDACTED = egress.REDACTED
# PAN-OS field-name fragments that mark a secret; matched anywhere in the name (the core list matches whole words).
SECRET_KEYS = ("password", "passwd", "phash", "secret", "community", "token", "passphrase", "credential",
               "private-key", "pre-shared", "psk", "api-key", "auth-key", "key-value")
NOT_SECRET = set()   # nothing in the answers this server reads is named like a secret without being one
DROP = ()


def _secret(name):
    n = name.lower()
    return any(h in n for h in SECRET_KEYS)


def is_secret(key):
    return (isinstance(key, str) and _secret(key)) or egress.is_secret(key, NOT_SECRET)


def _redact_own(obj):
    """The server's own word list (substring match), which the core list doesn't fully cover."""
    if isinstance(obj, dict):
        return {k: (REDACTED if v not in ("", None) else v) if isinstance(k, str) and _secret(k) else _redact_own(v)
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_own(x) for x in obj]
    return obj


def redact(obj):
    """Copy of obj with values under secret-looking keys replaced (this server's list, then the core's)."""
    return egress.redact(_redact_own(obj), NOT_SECRET, DROP)
