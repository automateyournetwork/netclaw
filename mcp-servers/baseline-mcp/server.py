#!/usr/bin/env python3
"""Read-only configuration standards preview. Transport: MCP stdio.

NETCLAW_BASELINE_SNAPSHOT selects a private, single-scope operator export.
N2N_PROTECTED_OPERATIONS installations use the named Border instead.
"""
from __future__ import annotations

import os
from pathlib import Path
import time

from baselines.assessment import assess, assess_group, remediation
from baselines.discovery import discover
from baselines.policy import candidate, model_candidate, resolve
from baselines.schema import Error, encode, fact_value, ident, require, resource_id, safe, sequence
from baselines.service import prepare
from baselines.sources import private_json, source


def _run(op,args,doc,now):
    versions, data, limit = doc['versions'],doc['evidence'],doc['resource_limit']
    age = doc['max_age_ms']
    roster = {r['id']:r for r in doc['resources']}
    if op=='catalog':
        return {'resources': sorted(roster), 'baselines':[
            {'id':v['definition']['id'],'version':v['version']} for v in versions]}
    if op=='draft':
        if args.get('suggestions') is not None:
            return model_candidate(args['name'],args['request'],args['suggestions'])
        return candidate(args['name'],'request','conversation',args['request'])
    ids = sequence(args.get('targets',[args.get('resource')]),limit,1)
    require(all(resource_id(k) in roster for k in ids) and len(ids)==len(set(ids)),'resource_unavailable')
    targets = [roster[k] for k in ids]
    service = ident(args['service']) if args.get('service') else None
    if op=='resolve':
        return resolve(versions,targets[0],service)
    if op=='prepare':
        return prepare(versions,targets,data,now,args['request'],args['answers'],service_id=service,max_age_ms=age)
    if op=='validate':
        changes = safe(args['changes'])
        require(isinstance(changes,dict) and changes,'proposed_changes_required')
        for key,val in changes.items():
            ident(key)
            fact_value(val)
        return assess(versions,targets[0],data,now,service=service,proposed=changes,max_age_ms=age)
    if op=='assess':
        result = assess_group(versions,targets,data,now,service=service,limit=limit,max_age_ms=age)
        result['recommendations'] = [rec for report in result['reports'] for rec in remediation(report)]
        return result
    if op=='discover':
        return discover(args['name'],targets,data,now,threshold=args['threshold'],max_age_ms=age)
    raise Error('unsupported_operation')


def preview(op,args,*,env=None):
    environment = os.environ if env is None else env
    try:
        require(environment.get('N2N_PROTECTED_OPERATIONS','0') in ('0',''), 'protected_route_required')
        path = environment.get('NETCLAW_BASELINE_SNAPSHOT')
        require(path,'snapshot_required')
        require(len(encode(args))<=65536,'input_limit')
        doc = source(private_json(Path(path)),offline=True)
        result = _run(op,args,doc,time.time_ns()//1000000)
        require(len(encode(result))<=131072,'narrow_the_scope')
        return {'outcome':'ok','authority':'offline_preview','result':result}
    except Error as exc:
        code = exc.code
    except (OSError, TypeError, KeyError, ValueError, IndexError, ImportError, RecursionError):
        code = 'invalid_snapshot_or_input'
    return {'outcome':'refused','authority':'offline_preview','code':code}


def build():
    from fastmcp import FastMCP
    mcp = FastMCP('configuration-baseline')

    @mcp.tool()
    def baseline_catalog() -> dict:
        """List the allowed resource identifiers and baseline versions in this private offline export."""
        return preview('catalog',{})

    @mcp.tool()
    def baseline_draft(name: str, request: str, suggestions: dict | None = None) -> dict:
        """Preview unapproved rules from a request. With suggestions, request is the source ID
        and suggestions contains model and items with line and requirement. No persistence."""
        return preview('draft',locals())

    @mcp.tool()
    def baseline_resolve(resource: str, service: str = '') -> dict:
        """Resolve only the approved rules, versions, conflicts and services for this resource."""
        return preview('resolve',locals())

    @mcp.tool()
    def baseline_prepare(request: str, targets: list[str], answers: dict, service: str = '') -> dict:
        """Prepare an approved service or SSH, HTTP, NTP or logging proposal. Recheck outstanding inputs. Never deploys."""
        return preview('prepare',locals())

    @mcp.tool()
    def baseline_validate(resource: str, changes: dict, service: str = '') -> dict:
        """Check a proposed map of configuration facts against the active export. Preview cannot authorize a change."""
        return preview('validate',locals())

    @mcp.tool()
    def baseline_assess(targets: list[str], service: str = '') -> dict:
        """Assess selected resources with recorded evidence. Check coverage and unknowns before citing compliance."""
        return preview('assess',locals())

    @mcp.tool()
    def baseline_discover(name: str, targets: list[str], threshold: int = 80) -> dict:
        """Review prevalence and suggested requirements for comparable groups. All suggestions remain drafts."""
        return preview('discover',locals())

    return mcp


if __name__ == '__main__':
    build().run(transport='stdio')
