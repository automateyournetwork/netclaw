# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Cisco ISE identity and authorization evidence (spec 267, AC30).

Read-only. Two ISE APIs are used, both with GET only:
  MnT (monitoring)  /admin/API/mnt/Version and /admin/API/mnt/Session/EndPointIPAddress/<ip>: the active session of an
                    address (user, endpoint MAC, network device and port, authorization profiles, security group,
                    posture and the downloadable ACL the session received).
  ERS (optional)    /ers/config/downloadableacl?filter=name.EQ.<name> and /ers/config/downloadableacl/<id>: the
                    contents of that downloadable ACL. ERS is disabled by default on ISE; without it the ACL is named
                    and reported as not evaluated, never assumed to permit.

A session is identity evidence about the endpoint now. It is not proof of what an access switch enforces: the
downloadable ACL is evaluated as the switch would apply it to traffic the endpoint sends, and a security group tag is
reported (TrustSec group policy is not evaluated in this release).
"""

from __future__ import annotations

import ipaddress
import re
import urllib.parse
import xml.etree.ElementTree as ET

from . import acl as _acl

MNT_VERSION = '/admin/API/mnt/Version'
MNT_SESSION = '/admin/API/mnt/Session/EndPointIPAddress/'
ERS_DACL = '/ers/config/downloadableacl'
_NAME = re.compile(r'^[A-Za-z0-9_.:-]{1,128}$')
_ID = re.compile(r'^[0-9a-fA-F-]{8,64}$')
NO_SESSION = 'Session data is not available'
FIELDS = ('user_name', 'calling_station_id', 'framed_ip_address', 'nas_ip_address', 'nas_port_id', 'network_device_name',
          'selected_azn_profiles', 'cts_security_group', 'posture_status', 'endpoint_policy', 'identity_group',
          'authentication_method', 'acs_server', 'auth_acs_timestamp', 'passed', 'failed')


class IseError(ValueError):
    pass


def allowed(path):
    """The only paths the ISE collector may GET."""
    if path == MNT_VERSION:
        return True
    if path.startswith(MNT_SESSION):
        try:
            ipaddress.ip_address(path[len(MNT_SESSION):])
            return True
        except ValueError:
            return False
    if path.startswith(ERS_DACL + '?filter=name.EQ.'):
        return bool(_NAME.match(urllib.parse.unquote(path.split('name.EQ.', 1)[1])))
    if path.startswith(ERS_DACL + '/'):
        return bool(_ID.match(path[len(ERS_DACL) + 1:]))
    return False


def parse_version(text):
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise IseError(f'version_unrecognized: {exc}') from exc
    v = root.findtext('version')
    if root.tag != 'product' or not v:
        raise IseError('version_unrecognized')
    return v


def parse_session(text):
    """MnT session XML -> session dict, or None when ISE has no session for the address."""
    if text is None:
        raise IseError('session_output_missing')
    if NO_SESSION in text:
        return None
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise IseError(f'session_unrecognized: {exc}') from exc
    if root.tag == 'mnt-rest-result':
        raise IseError('session_query_failed: ' + (root.findtext('internal-error-info') or root.findtext('description') or 'error'))
    if root.tag != 'sessionParameters':
        raise IseError(f'session_unrecognized: {root.tag}')
    s = {k: (root.findtext(k) or '').strip() or None for k in FIELDS}
    other = ' '.join(filter(None, [root.findtext('other_attr_string'), root.findtext('cisco_av_pair'),
                                   root.findtext('response')]))
    s['dacl'] = dacl_name(other)
    s['profiles'] = [p.strip() for p in (s['selected_azn_profiles'] or '').split(',') if p.strip()]
    s['passed'] = (s['passed'] or '').lower() == 'true' if s['passed'] is not None else None
    s['failed'] = (s['failed'] or '').lower() == 'true' if s['failed'] is not None else None
    return s


_DACL = re.compile(r'(?:#ACSACL#|xACSACLx)-IP-([A-Za-z0-9_.:-]+?)-[0-9a-fA-F]{8}\b')


def dacl_name(text):
    """The downloadable ACL a session received (`ACS:CiscoSecure-Defined-ACL=#ACSACL#-IP-NAME-5f3a1b2c`)."""
    m = _DACL.search(text or '')
    return m.group(1) if m else None


def parse_dacl(obj):
    """ERS DownloadableAcl JSON -> {'name', 'type', 'entries'} with entries parsed like an extended access list."""
    d = (obj or {}).get('DownloadableAcl')
    if not isinstance(d, dict) or 'dacl' not in d:
        raise IseError('dacl_unrecognized')
    kind = (d.get('daclType') or 'IPV4').upper()
    lines = [x.strip() for x in str(d['dacl']).replace('\r', '').split('\n') if x.strip()]
    entries = [e for e in (_acl.parse_entry(x, 'extended') for x in lines) if e is not None] if kind == 'IPV4' else []
    return {'name': d.get('name'), 'type': kind, 'entries': entries, 'lines': lines}


__all__ = ['allowed', 'parse_version', 'parse_session', 'parse_dacl', 'dacl_name', 'IseError', 'MNT_VERSION', 'MNT_SESSION', 'ERS_DACL']
