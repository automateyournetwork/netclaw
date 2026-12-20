"""Evidence identity and scope. No live I/O and no generic IOS fallback."""
from __future__ import annotations

import re

from .model import Clarification, Verdict

IOS = frozenset(('ios', 'iosxe'))
ROUTERS = IOS | {'nxos'}
SSH = ROUTERS | {'asa', 'ftd'}
TARGETED = ROUTERS | {'bigip'}
SECTIONS = {'devices': ROUTERS, 'bigip': {'bigip'}, 'asa': {'asa', 'ftd'}, 'netscaler': {'netscaler'}}
CONTROLLERS = ('aci', 'fmc', 'ise')
LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}')
REASONS = {'missing_platform': 'missing platform identity', 'unsupported_platform': 'unsupported platform',
           'conflicting_platform': 'conflicting platform evidence', 'wrong_section': 'unexpected evidence section',
           'unsupported_target': 'platform unavailable in targeted mode', 'invalid_evidence': 'invalid evidence shape'}


def canonical(value):
    if not isinstance(value, str):
        return None
    alias = value.strip().lower()
    return {'ios-xe': 'iosxe', 'ios_xe': 'iosxe', 'ios xe': 'iosxe', 'nx-os': 'nxos',
            'nx_os': 'nxos', 'big-ip': 'bigip', 'citrix-adc': 'netscaler'}.get(alias, alias) or None


class UnsupportedTarget(Exception):
    """The registered endpoint disagrees with the inventory before any connection."""

    def __init__(self, platform):
        self.platform = canonical(platform)
        super().__init__('unsupported_target')


def observed(version):
    """Require an OS marker. Hardware model, a generic version number and 'XE' alone are insufficient."""
    if isinstance(version, dict):
        details = version.get('version')
        details = details if isinstance(details, dict) else version
        value = details.get('os') or details.get('os_name')
        if value:
            return observed(str(value)) or canonical(value)
        version = ' '.join(str(details.get(k, '')) for k in ('platform', 'image_id'))
    if not isinstance(version, str):
        return None
    for pattern, platform in ((r'\bNX[ _-]?OS\b|\bNexus Operating System\b', 'nxos'),
                              (r'\bIOS[ _-]?XR\b', 'iosxr'), (r'\bIOS[ _-]?XE\b', 'iosxe'),
                              (r'\bIOS\b', 'ios'), (r'\bJUNOS\b', 'junos'),
                              (r'\bArista\b|\bEOS\b', 'eos'), (r'\bAdaptive Security Appliance\b', 'asa'),
                              (r'\bFirepower Threat Defense\b', 'ftd')):
        if re.search(pattern, version, re.I):
            return platform
    return None


def _safe(value):
    return value if isinstance(value, str) and LABEL.fullmatch(value) else 'unknown'


def gap(name, platform, reason, source, tenant=None):
    return {'device': _safe(name), 'platform': _safe(canonical(platform)), 'reason': reason,
            'source': source, 'tenant': tenant}


def resolve(section, row):
    if not isinstance(row, dict) or not isinstance(row.get('outputs', {}), dict):
        return None, 'invalid_evidence'
    allowed = SECTIONS[section]
    declared = canonical(row.get('platform', row.get('os')))
    version = row.get('outputs', {}).get('show version')
    if version is not None and not isinstance(version, (str, dict)):
        return declared, 'invalid_evidence'
    found = observed(version)
    # A dedicated section provides the type for historical snapshots. The generic devices map does not.
    default = {'asa': 'asa', 'bigip': 'bigip', 'netscaler': 'netscaler'}.get(section)
    if ('platform' in row or 'os' in row) and not declared:
        return None, 'missing_platform'
    if declared and declared not in SSH | {'bigip', 'netscaler'}:
        return declared, 'unsupported_platform'
    pair = {declared, found}
    if declared and found and declared != found and not (pair <= IOS or pair <= {'ftd', 'asa'}):
        return declared, 'conflicting_platform'
    platform = found or declared or default
    if not platform:
        return None, 'missing_platform'
    if platform not in allowed:
        return platform, 'wrong_section' if platform in SSH | {'bigip', 'netscaler'} else 'unsupported_platform'
    return platform, None


def prepare(snapshot, tenant):
    """Scope before parsing, including controllers, discovery omissions and malformed rows."""
    scoped, gaps = dict(snapshot), []
    registrations = snapshot.get('platform_gaps') or []
    all_rows = [v for section in SECTIONS for v in (snapshot.get(section) or {}).values()]
    all_rows.extend(snapshot.get(k) for k in CONTROLLERS)
    tenants = {v['tenant'] for v in all_rows + list(registrations)
               if isinstance(v, dict) and isinstance(v.get('tenant'), str) and v['tenant']}
    if tenant is None and len(tenants) > 1:
        raise Clarification('tenant', 'The evidence covers several tenants. Which tenant or customer applies?', sorted(tenants))

    def within(v):
        return not isinstance(v, dict) or tenant is None or v.get('tenant') in (None, tenant)

    for key in CONTROLLERS:
        if not within(snapshot.get(key)):
            scoped.pop(key, None)
    for item in registrations:
        if not isinstance(item, dict) or not within(item):
            continue
        reason = item.get('reason')
        if not isinstance(reason, str) or reason not in REASONS:
            reason = 'invalid_evidence'
        source = item.get('source')
        gaps.append(gap(item.get('device'), item.get('platform'), reason,
                        source if source in ('inventory', 'testbed') else 'snapshot'))
    for section in SECTIONS:
        scoped[section] = {}
        for name, row in (snapshot.get(section) or {}).items():
            if not within(row):
                continue
            platform, reason = resolve(section, row)
            if reason:
                gaps.append(gap(name, platform, reason, section))
                continue
            scoped[section][name] = dict(row, platform=platform)
    for item in gaps:
        item.pop('tenant')
    scoped.pop('platform_gaps', None)
    return scoped, gaps


def report(result, gaps):
    if not gaps:
        return result
    result.platform_gaps = gaps
    if result.verdict is Verdict.ALLOWED:
        result.verdict = Verdict.CONDITIONAL
        result.explanation = result.explanation.replace('Verdict ALLOWED', 'Verdict CONDITIONAL', 1)
        result.limitations = [s for s in result.limitations if not s.startswith('ALLOWED covers ')]
    notes = [f"{g['device']} ({g['platform']}) excluded due to {REASONS[g['reason']]}" for g in gaps[:12]]
    if len(gaps) > len(notes):
        notes.append(f"{len(gaps) - len(notes)} more platform gaps are listed in the structured report")
    result.limitations[:0] = notes
    result.explanation += '\n' + '\n'.join(notes)
    return result
