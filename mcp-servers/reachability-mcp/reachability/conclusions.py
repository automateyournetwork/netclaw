# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Persisted conclusions and their invalidation (spec 269, AC16).

Each analysis can be stored with a fingerprint of the evidence it used (per device, a hash of the collected output).
On the next analysis:
  - earlier conclusions for the same flow are checked: still valid (the evidence is unchanged and fresh), expired
    (older than the freshness limit) or invalidated (a device's evidence changed or is no longer present);
  - conclusions for other flows that used a device whose evidence changed are invalidated too.
A stored conclusion is historical evidence: it is reported, never used instead of the current analysis.
The store is a private JSON file (0600), bounded in size, and holds no device output and no credentials.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

MAX_ENTRIES = 500


def _flow(request):
    d = request.as_dict()
    return '|'.join(str(x) for x in (d['source']['original'], d['destination']['original'], d.get('protocol'),
                                     d.get('destination_ports'), d.get('vrf'), d.get('tenant')))


class Store:
    def __init__(self, path):
        self.path = Path(path)
        try:
            self.entries = json.loads(self.path.read_text())
            if not isinstance(self.entries, list):
                self.entries = []
        except (OSError, ValueError):
            self.entries = []

    def save(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as fh:
            json.dump(self.entries[-MAX_ENTRIES:], fh)
        os.replace(tmp, self.path)

    def apply(self, result, now_ms, max_age_ms):
        """Check earlier conclusions against `result`'s evidence, invalidate affected ones, record `result`.
        Returns the summary also placed in result.conclusions."""
        current = {k: v['sha256'] for k, v in (result.fingerprints or {}).items()}
        flow = _flow(result.request)
        prior, others = [], 0
        for e in self.entries:
            if e.get('status') not in ('current', 'valid'):
                continue
            changed = sorted(d for d, sha in e.get('devices', {}).items() if d in current and current[d] != sha)
            if e['flow'] != flow:
                if changed:
                    e.update(status='invalidated', reason=f"evidence of {', '.join(changed)} changed", invalidated_ms=now_ms)
                    # Spec 277 (AC48): only the requester's own tenant's conclusions are counted in what is reported.
                    others += e['flow'].rsplit('|', 1)[-1] == flow.rsplit('|', 1)[-1]
                continue
            missing = sorted(d for d in e.get('devices', {}) if d not in current)
            if changed:
                status, reason = 'invalidated', f"evidence of {', '.join(changed)} changed since it was concluded"
            elif missing:
                status, reason = 'invalidated', f"{', '.join(missing)} is not in the current evidence"
            elif now_ms - e['created_ms'] > max_age_ms:
                status, reason = 'expired', 'older than the freshness limit'
            elif e['verdict'] != result.verdict.value:
                status, reason = 'superseded', f"the verdict is now {result.verdict.value}"
            else:
                status, reason = 'valid', 'same evidence and verdict'
            prior.append({'id': e['id'], 'verdict': e['verdict'], 'created_ms': e['created_ms'], 'status': status, 'reason': reason})
            e.update(status='superseded' if status == 'valid' else status, reason=reason, checked_ms=now_ms)
        self.entries.append({'id': result.id, 'flow': flow, 'verdict': result.verdict.value, 'created_ms': result.created_ms,
                             'devices': current, 'status': 'current'})
        self.save()
        summary = {'prior': prior, 'invalidated_other_flows': others, 'stored': result.id}
        result.conclusions = summary
        changed_prior = [p for p in prior if p['status'] in ('invalidated', 'superseded')]
        for p in changed_prior:
            result.contributing.append({'statement': f"an earlier conclusion for this flow ({p['verdict']}) is {p['status']}: {p['reason']}"})
        if others:
            result.limitations.append(f'{others} stored conclusion(s) for other flows were invalidated because evidence they used changed')
        return summary


__all__ = ['Store', 'MAX_ENTRIES']
