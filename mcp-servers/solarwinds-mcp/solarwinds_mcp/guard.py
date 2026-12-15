"""What the server may ask SolarWinds (SWQL), and what it may show.

Every query passes check() before it leaves (swis.py has no other way to send one), and every
answer passes redact() before a tool sees it. A query written by a caller (solarwinds_query)
passes check_query(), which is check() plus a row limit.

check(swql):
  - ONE statement that starts with SELECT. No ';', no comments ('--', '/* */'), no double quotes,
    back-ticks or other characters SWQL does not need outside a '...' string; balanced brackets.
  - No verb words anywhere outside strings: INSERT, UPDATE, DELETE, INVOKE, CREATE, DROP, ALTER,
    EXEC, MERGE, TRUNCATE, INTO, BULKUPDATE, BULKDELETE ... (SWIS changes data through its Invoke /
    Create / Update / Delete / BulkUpdate / BulkDelete endpoints, which the client never calls; this
    is the second lock on the same door).
  - No name that holds credentials, wherever it appears (entity after FROM or JOIN, a navigation
    property such as n.NodeSettings.x, a column, an alias; plain or in [brackets]). Each dotted part
    of each name is checked on its own: Orion.Credential*, Orion.SNMPv3Credentials, Orion.Accounts,
    Orion.UserSettings, Orion.NodeSettings, Orion.WebsiteSettings and every other *Settings entity,
    NCM connection profiles, discovery profiles, alert action properties, the NCM config archive (Cirrus.ConfigArchive); and columns named like
    Community, RWCommunity, *Password*, *Secret*, *Passphrase*, *PrivateKey*, *Token*, ...Key.
  - No SELECT * (or alias.*): name the columns, so a credential column can't come along unseen.
    COUNT(*) and multiplication are fine.

check_query(swql, limit, maximum): as check(), then every top-level SELECT (each side of a UNION)
  must carry TOP n with n <= maximum; when it has none, TOP <limit> is written in.

redact(obj): any field whose name marks a secret is replaced at any depth: the core's list
(_compat.is_secret) plus the SolarWinds spellings it doesn't split (RWCommunity, SNMPV3AuthKey...).
"""
import re

from . import _compat as egress

MAX_LENGTH = 20000
REDACTED = egress.REDACTED

VERBS = {"INSERT", "UPDATE", "DELETE", "INVOKE", "CREATE", "DROP", "ALTER", "EXEC", "EXECUTE", "MERGE", "TRUNCATE",
         "GRANT", "REVOKE", "INTO", "BULKUPDATE", "BULKDELETE", "UPSERT", "REPLACE_INTO", "CALL", "SHUTDOWN",
         "BACKUP", "RESTORE", "OPENROWSET", "OPENQUERY", "XP_CMDSHELL"}
# Words that end an expression list or are never an operand: a '*' next to one is not multiplication.
KEYWORDS = {"SELECT", "DISTINCT", "ALL", "TOP", "FROM", "WHERE", "AS", "AND", "OR", "NOT", "IN", "LIKE", "JOIN",
            "ON", "GROUP", "BY", "ORDER", "HAVING", "UNION", "INNER", "LEFT", "RIGHT", "OUTER", "FULL", "CROSS",
            "WITH", "IS", "BETWEEN", "CASE", "WHEN", "THEN", "ELSE", "END", "ASC", "DESC", "EXCEPT", "INTERSECT"}

# Part of a name (lower case) that marks credentials, whatever surrounds it.
SENSITIVE = re.compile(r"passw|pwd|secret|passphrase|private_?key|community|credential|token|api_?key|authkey|"
                       r"auth_?key|privkey|priv_?key|privacykey|encryptionkey|sharedkey|snmpv3|connectionprofile|"
                       r"discoveryprofile|oauth|saml|configarchive|configcache|configsnippet")
# Whole name parts (lower case) that are refused: the account table and its navigation, alert action properties
# (they hold the credentials actions run with). Anything ending in 'settings' is refused as well.
# "config" is the NCM device configuration text (Cirrus.ConfigArchive.Config): it carries passwords and keys.
SENSITIVE_NAMES = {"accounts", "account", "actionsproperties", "actionproperties", "actionsproperty", "smtpserver",
                   "config"}
# Named like secrets but aren't (lower case): shown, and may be asked for.
NOT_SECRET = {"iskey"}
DROP = ()

_TOKEN = re.compile(r"""
    (?P<ws>[ \t\r\n]+)
  | (?P<str>'(?:[^']|'')*')
  | (?P<brk>\[[^\[\]]*\])
  | (?P<num>[0-9]+(?:\.[0-9]+)?)
  | (?P<param>@[A-Za-z_][A-Za-z0-9_]*)
  | (?P<id>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op><=|>=|<>|!=|[.,()*+\-/%=<>])
""", re.X)
_PARAM_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


class GuardError(ValueError):
    pass


def _tokens(swql):
    """[(kind, text, start, end)] without whitespace; GuardError on anything SWQL does not need."""
    out, pos = [], 0
    while pos < len(swql):
        if swql.startswith(("--", "/*", "*/"), pos):
            raise GuardError("refused: comments are not allowed in a query")
        m = _TOKEN.match(swql, pos)
        if not m:
            ch = swql[pos]
            if ch == ";":
                raise GuardError("refused: one statement only (no ';')")
            if ch == "'":
                raise GuardError("refused: a '...' string is not closed")
            raise GuardError(f"refused: character {ch!r} is not allowed outside a '...' string")
        if m.lastgroup != "ws":
            out.append((m.lastgroup, m.group(), m.start(), m.end()))
        pos = m.end()
    return out


def sensitive(part):
    """True when one part of a name (Orion.Nodes.Community -> 'Community') marks credentials."""
    low = str(part).strip().lower()
    if not low or low in NOT_SECRET:
        return False
    return bool(SENSITIVE.search(low)) or low in SENSITIVE_NAMES or low.endswith("settings") \
        or egress.is_secret(part, NOT_SECRET)


def _names(tok):
    """The name parts a token holds: an identifier is one part; [Orion.Nodes] or [a b] may be several."""
    kind, text = tok[0], tok[1]
    if kind == "id":
        return [text]
    if kind == "brk":
        return [p for p in re.split(r"[^A-Za-z0-9_]+", text[1:-1]) if p]
    return []


def _operand_end(tok):
    return tok[0] in ("num", "str", "param", "brk") or tok[1] == ")" or (tok[0] == "id" and tok[1].upper() not in KEYWORDS)


def _operand_start(tok):
    return tok[0] in ("num", "str", "param", "brk") or tok[1] in ("(", "-", "+") \
        or (tok[0] == "id" and tok[1].upper() not in KEYWORDS)


def _scan(swql):
    if not isinstance(swql, str) or not swql.strip():
        raise GuardError("swql must be a SELECT statement")
    if len(swql) > MAX_LENGTH:
        raise GuardError(f"refused: the query is longer than {MAX_LENGTH} characters")
    toks = _tokens(swql)
    if not toks or toks[0][0] != "id" or toks[0][1].upper() != "SELECT":
        raise GuardError("refused: only a SELECT statement is allowed")
    depth = 0
    for i, tok in enumerate(toks):
        kind, text = tok[0], tok[1]
        if text == "(":
            depth += 1
        elif text == ")":
            depth -= 1
            if depth < 0:
                raise GuardError("refused: unbalanced brackets")
        for part in _names(tok):
            if part.upper() in VERBS:
                raise GuardError(f"refused: {part.upper()} is not allowed; this server only reads (SELECT)")
            if sensitive(part):
                raise GuardError(f"refused: '{part}' names credentials or settings that are not readable through "
                                 "this server")
        if text == "*" and kind == "op":
            prev, nxt = (toks[i - 1] if i else None), (toks[i + 1] if i + 1 < len(toks) else None)
            count_star = (prev and nxt and prev[1] == "(" and nxt[1] == ")" and i >= 2
                          and toks[i - 2][0] == "id" and toks[i - 2][1].upper() == "COUNT")
            product = prev and nxt and _operand_end(prev) and _operand_start(nxt)
            if not (count_star or product):
                raise GuardError("refused: SELECT * is not allowed; name the columns you need "
                                 "(solarwinds_describe_entity lists them)")
    if depth:
        raise GuardError("refused: unbalanced brackets")
    return toks


def check(swql):
    """swql if it is one read-only SELECT that names nothing secret, else GuardError."""
    _scan(swql)
    return swql


def check_query(swql, limit, maximum):
    """A caller's query: as check(), with TOP n (n <= maximum) on every top-level SELECT; TOP <limit> is
    written in where there is none. Returns the query to send."""
    toks = _scan(swql)
    inserts, depth = [], 0
    for i, tok in enumerate(toks):
        if tok[1] == "(":
            depth += 1
        elif tok[1] == ")":
            depth -= 1
        if depth or tok[0] != "id" or tok[1].upper() != "SELECT":
            continue
        j, after, top = i + 1, tok[3], None
        while j < len(toks) and toks[j][0] == "id" and toks[j][1].upper() in ("DISTINCT", "ALL", "TOP"):
            if toks[j][1].upper() == "TOP":
                nxt = toks[j + 1] if j + 1 < len(toks) else None
                if not nxt or nxt[0] != "num" or "." in nxt[1]:
                    raise GuardError("refused: TOP must be followed by a whole number")
                if j + 2 < len(toks) and toks[j + 2][0] == "id" and toks[j + 2][1].upper() == "PERCENT":
                    raise GuardError("refused: TOP n PERCENT is not allowed; give a number of rows")
                top = int(nxt[1])
                j += 2
            else:
                after = toks[j][3]
                j += 1
        if top is None:
            inserts.append(after)
        elif not 0 < top <= maximum:
            raise GuardError(f"refused: TOP {top} is over the limit of {maximum} rows")
    for pos in reversed(inserts):
        swql = f"{swql[:pos]} TOP {int(limit)}{swql[pos:]}"
    return swql


def check_parameters(parameters):
    """{name: plain value} for @placeholders, else GuardError. Values travel as data, never as SWQL."""
    if parameters is None:
        return {}
    if not isinstance(parameters, dict):
        raise GuardError("parameters must be an object of name: value")
    for k, v in parameters.items():
        if not isinstance(k, str) or not _PARAM_NAME.match(k):
            raise GuardError(f"parameter name '{k}' must be letters, digits and _")
        if k in ("swql", "self"):
            raise GuardError(f"parameter name '{k}' is not allowed")
        if v is not None and not isinstance(v, (str, int, float, bool)):
            raise GuardError(f"parameter '{k}' must be text, a number or true/false")
        if isinstance(v, str) and len(v) > 2000:
            raise GuardError(f"parameter '{k}' is longer than 2000 characters")
    return dict(parameters)


def is_secret(key):
    """True when a result field's name marks a secret (the core's words, plus SolarWinds spellings)."""
    low = re.sub(r"[^a-z0-9_]", "", str(key).lower())
    if low in NOT_SECRET:
        return False
    return egress.is_secret(key, NOT_SECRET) or bool(SENSITIVE.search(low))


def _redact_own(obj):
    if isinstance(obj, dict):
        return {k: (REDACTED if is_secret(k) and v not in (None, "", [], {}) else _redact_own(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_own(v) for v in obj]
    return obj


def redact(obj):
    """A copy of obj with secret-named fields replaced at any depth."""
    return _redact_own(egress.redact(obj, NOT_SECRET, DROP))
