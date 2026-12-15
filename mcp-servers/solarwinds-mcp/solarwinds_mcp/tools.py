"""The tools as plain functions (server.py wraps them for MCP). Every one only reads."""
import json
import time

from . import guard
from .settings import TARGETS, get_settings, verify
from .swis import get_client

ORION_VERSION_SWQL = "SELECT TOP 20 EngineVersion, ServerType FROM Orion.Engines"


# -- SWQL ----------------------------------------------------------------------------------------------
def query_swql(swql, parameters=None, max_rows=500):
    """A caller's SWQL SELECT, through guard.check_query (read-only, nothing secret, TOP n) and two caps:
    max_rows, and query_max_chars of JSON."""
    s = get_settings()
    max_rows = max(1, min(int(max_rows), s.query_max_rows))
    params = guard.check_parameters(parameters)
    # one row more than asked, so 'truncated' is known without fetching everything
    guarded = guard.check_query(swql, limit=min(max_rows + 1, s.query_max_rows), maximum=s.query_max_rows)
    rows = get_client().query(guarded, **params)
    results, size, cut = [], 2, False
    for row in rows[:max_rows]:
        size += len(json.dumps(row, default=str)) + 2
        if size > s.query_max_chars and results:
            cut = True
            break
        results.append(row)
    out = {"count": len(rows), "truncated": len(rows) > max_rows or cut, "results": results}
    if cut:
        out["note"] = (f"answer cut at {len(results)} rows to stay under {s.query_max_chars} characters; select "
                       "fewer columns or narrow the WHERE clause")
    return out


def list_entities(contains=""):
    rows = get_client().query(
        "SELECT TOP 300 FullName, Description FROM Metadata.Entity "
        "WHERE FullName LIKE @pattern AND IsAbstract = false ORDER BY FullName", pattern=f"%{contains}%")
    return {"count": len(rows), "entities": rows}


def describe_entity(name):
    rows = get_client().query(
        "SELECT Name, Type, IsNavigable, Description FROM Metadata.Property "
        "WHERE EntityName = @name ORDER BY Name", name=name)
    if not rows:
        raise LookupError(f"no entity named '{name}'; use solarwinds_list_entities to find the full name")
    return {"entity": name, "properties": rows}


# -- health ----------------------------------------------------------------------------------------------
def solarwinds_health():
    started = time.monotonic()
    nodes = get_client().query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")[0]["Nodes"]
    out = {"status": "ok", "nodes_visible": nodes, "latency_ms": round((time.monotonic() - started) * 1000),
           "tls_verified": verify(TARGETS.current()) is not False}
    if not out["tls_verified"]:
        out["warning"] = "TLS verification is off (SOLARWINDS_VERIFY_TLS=false); set SOLARWINDS_CA_BUNDLE instead"
    return out


def orion_version():
    """The Orion Platform version of the main polling engine (for the probe), or None."""
    rows = get_client().query(ORION_VERSION_SWQL)
    main = [r for r in rows if str(r.get("ServerType") or "").lower() == "primary"] or rows
    return str(main[0].get("EngineVersion") or "") or None if main else None
