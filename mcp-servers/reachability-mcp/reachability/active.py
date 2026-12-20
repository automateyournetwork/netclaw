# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Active verification under independent authorization (spec 276, AC51).

The analysis itself is passive: it reads configuration and state. Active verification sends traffic (ping and
traceroute from a managed router), so it is never run on the analysis's own say-so:

1. **Plan.** `plan(result)` proposes the active checks: ICMP echo and traceroute from the first managed IOS/IOS-XE
   hop, sourced from the interface that faces the client, in the flow's VRF. Every token in a command is validated
   (address, VRF name, interface name); nothing else can be planned. The plan has a hash over the flow, the devices and
   the exact commands.
2. **Authorize.** A person other than the requester approves that exact plan with `approve_active.py`, which mints an
   authorization: the plan hash, requester, approver, issue and expiry times (at most 60 minutes) and a single-use
   nonce, signed with HMAC-SHA256 under the approval key. The key lives in a 0600 file that the approver and the
   analysis server read; it is never an argument of, or returned by, any tool the agent calls.
3. **Verify and run.** `verify()` refuses an authorization that is not signed with the key, names another plan, has
   expired, lives too long, is approved by the requester, or was used before (the nonce ledger, 0600). Only then are
   the planned commands, exactly, run (a runner that allows nothing else), within the command budget.
4. **Compare.** Results are operational evidence of class `active` compared with the analysis: agreement adds
   confidence; disagreement is a conflict, never silently preferred over the passive analysis (ICMP may be filtered
   where TCP is not, and the probe's source is the router's interface, not the client).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import stat
import time

MAX_LIFETIME_MS = 60 * 60 * 1000
_IFACE = re.compile(r'^[A-Za-z][A-Za-z0-9./:-]{0,63}$')
_VRF = re.compile(r'^[A-Za-z0-9_.:-]{1,32}$')
_PING = re.compile(r'^ping (?:vrf [A-Za-z0-9_.:-]{1,32} )?(?:ipv6 )?[0-9A-Fa-f.:]+ source [A-Za-z][A-Za-z0-9./:-]{0,63} repeat 5 timeout 2$')
_TRACE = re.compile(r'^traceroute (?:vrf [A-Za-z0-9_.:-]{1,32} )?(?:ipv6 )?[0-9A-Fa-f.:]+ source [A-Za-z][A-Za-z0-9./:-]{0,63} '
                    r'probe 1 timeout 2 ttl 1 15$')


class AuthorizationError(ValueError):
    pass


def command_allowed(command):
    return bool(_PING.match(command or '') or _TRACE.match(command or ''))


def plan(result, platforms):
    """The active checks for a result (`AnalysisResult.as_dict()`), or None when no managed IOS/IOS-XE first hop with a
    client-facing interface is on a forward path. `platforms` maps device name to platform."""
    req = result.get('request') or {}
    src = (req.get('source') or {}).get('address')
    dst = (req.get('destination') or {}).get('address')
    try:
        dst_ip = ipaddress.ip_address(dst)
    except (TypeError, ValueError):
        return None
    items, seen = [], set()
    for p in result.get('paths') or []:
        if p.get('direction') != 'forward' or not p.get('hops'):
            continue
        h = p['hops'][0]
        ingress = ((h.get('packet') or {}).get('ingress'))
        if platforms.get(h['device']) not in ('ios', 'iosxe') or not ingress or not _IFACE.match(ingress):
            continue
        vrf = h.get('vrf') or 'default'
        if vrf != 'default' and not _VRF.match(vrf):
            continue
        if (h['device'], vrf, ingress) in seen:
            continue
        seen.add((h['device'], vrf, ingress))
        v = f'vrf {vrf} ' if vrf != 'default' else ''
        fam = 'ipv6 ' if dst_ip.version == 6 else ''
        for kind, cmd in (('icmp-echo', f'ping {v}{fam}{dst_ip} source {ingress} repeat 5 timeout 2'),
                          ('traceroute', f'traceroute {v}{fam}{dst_ip} source {ingress} probe 1 timeout 2 ttl 1 15')):
            assert command_allowed(cmd), cmd
            items.append({'device': h['device'], 'kind': kind, 'command': cmd, 'vrf': vrf, 'source_interface': ingress,
                          'analysis_path': p['id'], 'analysis_status': p['status']})
    if not items:
        return None
    body = {'flow': {'source': src, 'destination': dst, 'protocol': req.get('protocol'), 'ports': req.get('destination_ports')},
            'items': [{k: i[k] for k in ('device', 'command')} for i in items]}
    return {'plan_hash': hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest(), 'flow': body['flow'], 'items': items,
            'sends_traffic': True,
            'note': 'active checks send ICMP probes from the router, sourced from its client-facing interface; they need an '
                    'independent authorization of this exact plan (approve_active.py) and are never run without one'}


def read_key(path):
    st = os.stat(path)
    if stat.S_IMODE(st.st_mode) & 0o077:
        raise AuthorizationError('the approval key file must not be readable by group or others (chmod 600)')
    key = open(path, 'rb').read().strip()
    if len(key) < 32:
        raise AuthorizationError('the approval key is shorter than 32 bytes')
    return key


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def _unb64(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def approve(plan_obj, key, *, approver, requester, minutes=15, now_ms=None):
    """Mint an authorization for exactly this plan. Run by the approver, outside the agent."""
    if not approver or not requester or approver.strip().lower() == requester.strip().lower():
        raise AuthorizationError('the approver must be named and must not be the requester')
    now_ms = now_ms or int(time.time() * 1000)
    life = int(minutes) * 60000
    if not 0 < life <= MAX_LIFETIME_MS:
        raise AuthorizationError('an authorization lives at most 60 minutes')
    payload = {'v': 1, 'plan_hash': plan_obj['plan_hash'], 'requester': requester, 'approver': approver, 'issued_ms': now_ms,
               'expires_ms': now_ms + life, 'nonce': secrets.token_hex(16), 'commands': len(plan_obj['items'])}
    body = _b64(json.dumps(payload, sort_keys=True).encode())
    return body + '.' + hmac.new(key, body.encode(), hashlib.sha256).hexdigest()


def verify(token, plan_obj, key, *, requester, ledger, now_ms=None):
    """The authorization's payload when it is valid for this plan and requester, used once; AuthorizationError
    otherwise. The nonce is recorded before any command runs."""
    now_ms = now_ms or int(time.time() * 1000)
    try:
        body, sig = token.strip().split('.', 1)
        payload = json.loads(_unb64(body))
    except (ValueError, AttributeError) as exc:
        raise AuthorizationError('the authorization is not well formed') from exc
    if not hmac.compare_digest(hmac.new(key, body.encode(), hashlib.sha256).hexdigest(), sig):
        raise AuthorizationError('the authorization is not signed with the approval key')
    if payload.get('v') != 1 or payload.get('plan_hash') != plan_obj['plan_hash']:
        raise AuthorizationError('the authorization is for a different plan; the evidence or the question has changed: approve again')
    if payload.get('commands') != len(plan_obj['items']):
        raise AuthorizationError('the authorization covers a different number of commands')
    if (payload.get('requester') or '').lower() != (requester or '').lower():
        raise AuthorizationError('the authorization was issued for another requester')
    if not payload.get('approver') or payload['approver'].lower() == (requester or '').lower():
        raise AuthorizationError('the approver is the requester: active verification needs an independent approver')
    if payload['expires_ms'] - payload['issued_ms'] > MAX_LIFETIME_MS or payload['issued_ms'] > now_ms + 60000:
        raise AuthorizationError('the authorization lifetime is not acceptable')
    if now_ms > payload['expires_ms']:
        raise AuthorizationError('the authorization has expired')
    used = set()
    if os.path.exists(ledger):
        used = {line.split()[0] for line in open(ledger) if line.strip()}
    if payload['nonce'] in used:
        raise AuthorizationError('the authorization was already used')
    fd = os.open(ledger, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, 'a') as f:
        f.write(f"{payload['nonce']} {now_ms} {payload['plan_hash'][:16]} {payload['approver']}\n")
    return payload


def parse_ping(text):
    m = re.search(r'Success rate is (\d+) percent \((\d+)/(\d+)\)', text or '')
    if not m:
        sent = re.search(r'Sending (\d+),', text or '')
        if not sent:
            return None
        marks = ''.join(re.findall(r'^[!.UQM?&]+\s*$', text, re.M)).strip()
        return {'partial': True, 'received': marks.count('!'), 'answered_so_far': len(marks), 'sent': int(sent.group(1))}
    return {'success_percent': int(m.group(1)), 'received': int(m.group(2)), 'sent': int(m.group(3))}


def parse_traceroute(text):
    hops = []
    for line in (text or '').splitlines():
        m = re.match(r'^\s*(\d+)\s+(.*)$', line)
        if not m:
            continue
        rest = m.group(2)
        ip = re.search(r'(\d+\.\d+\.\d+\.\d+|[0-9A-Fa-f]*:[0-9A-Fa-f:]+)', rest)
        hops.append({'ttl': int(m.group(1)), 'address': ip.group(1) if ip and '*' not in rest.split()[0] else None,
                     'timeout': rest.strip().startswith('*')})
    return hops or None


def compare(item, output):
    """One executed check against the analysis."""
    out = {'device': item['device'], 'kind': item['kind'], 'command': item['command'], 'analysis_status': item['analysis_status']}
    if item['kind'] == 'icmp-echo':
        r = parse_ping(output)
        out['observed'] = r
        if r is None:
            out['status'] = 'unreadable'
        elif r.get('partial'):
            out['status'] = 'agrees' if r['received'] and item['analysis_status'] in ('ALLOWED', 'CONDITIONAL') else 'incomplete'
        elif r['received'] > 0:
            out['status'] = 'agrees' if item['analysis_status'] in ('ALLOWED', 'CONDITIONAL') else 'disagrees'
        else:
            out['status'] = 'disagrees' if item['analysis_status'] == 'ALLOWED' else 'agrees'
    else:
        hops = parse_traceroute(output)
        out['observed'] = {'hops': hops}
        out['status'] = 'recorded' if hops else 'unreadable'
    return out


__all__ = ['plan', 'approve', 'verify', 'read_key', 'command_allowed', 'parse_ping', 'parse_traceroute', 'compare',
           'AuthorizationError', 'MAX_LIFETIME_MS']
