"""One-time, offline iN2N enrollment on private volumes, before either role starts."""

import json
import os
from pathlib import Path
from bgp.federation import certs
from bgp.federation.manager import FederationManager
from bgp.federation.risk import RiskManager
from bgp.federation.runtime import selected, private_dir, write_private
from specialties import SPECIALTIES, PROFILES, PORT, name_for


def enroll():
    os.umask(0o077)
    device = os.environ["NETCLAW_NXOS_DEVICE"]
    risk = name_for(device)
    root = selected(initialize=True).fence(initialize=True)
    manager = FederationManager(base_dir=str(root.base))
    hub = RiskManager(manager)
    try:
        current = hub.get_risk()
        if current["risk_name"] not in (None, "", risk) or current["role"] not in ("standalone", "border"):
            raise ValueError("Existing Risk does not match")
        hub.set_role("border", risk_name=risk, description="NexusClaw " + device, enabled_stacks="both")
        hub.ensure_self_identity(risk)
        hub.ensure_risk_ca()
        cert = hub.hub_credential()[0]
        anchor = hub.risk_ca_pem()
        if not certs.verify_chain(cert, anchor, expected_san=risk + "/border")[0]:
            # A standalone eN2N peer may already have an unnamed Risk hub.
            # Migrate only its empty, default identity. Preserve its CA and key.
            if (
                current["risk_name"]
                or hub.list_members()
                or not certs.verify_chain(cert, anchor, expected_san="risk/border")[0]
            ):
                raise ValueError("Existing hub name requires review")
            cert = hub.hub_credential(renew=True)[0]
            if not certs.verify_chain(cert, anchor, expected_san=risk + "/border")[0]:
                raise ValueError("Hub certificate verification failed")
        for name, skill in SPECIALTIES.items():
            member_id = risk + "/" + name
            path = private_dir(Path("/members") / name)
            home = private_dir(path / "home")
            env = dict(os.environ, HOME=str(path), OPENCLAW_STATE_DIR=str(home))
            rt = selected(env, initialize=True).fence(initialize=True)
            if rt.home != home:
                raise ValueError("Unexpected member installation")
            config = {"mcp": {"servers": {}}}
            if rt.config.exists():
                if json.loads(rt.config.read_bytes()) != config:
                    raise ValueError("Unexpected tools")
            else:
                write_private(rt.config, config)
            db = FederationManager(base_dir=str(rt.base))
            try:
                member = RiskManager(db)
                have = hub.get_member(member_id)
                if have:
                    identity = member.protected_enrollment() or {}
                    if (
                        identity.get("member_id") != member_id
                        or identity.get("installation_id") != rt.installation
                        or identity.get("enrollment_generation") != have.get("enrollment_generation")
                        or have.get("state") == "revoked"
                        or member.risk_anchor() != hub.risk_ca_pem()
                        or member.self_member_id() != member_id
                        or RiskManager.specialty_count(have["scope"]) != 1
                        or not hub.covers(have, skill)
                    ):
                        raise ValueError("Existing enrollment requires review")
                    continue
                if member.protected_enrollment() or member.risk_anchor():
                    raise ValueError("Detached member identity requires review")
                member.set_role(
                    "member",
                    risk_name=risk,
                    enabled_stacks="in2n",
                    border_endpoint=f"127.0.0.1:{PORT}",
                    self_member_id=member_id,
                )
                member.ensure_self_identity(member_id)
                ticket = hub.add_member(name, profile=PROFILES[name], specialty=[skill], ttl_seconds=300)
                member.store_risk_anchor(hub.risk_ca_pem())
                receipt = hub.consume_token(
                    ticket.pop("enrollment_token"),
                    member_id,
                    member.self_cert_pem(),
                    runtime_kind="process",
                    display_name="Nexus " + name,
                    transport_binding="loopback",
                    installation_id=rt.installation,
                )
                member.store_protected_enrollment(
                    {k: receipt[k] for k in ("member_id", "installation_id", "enrollment_generation")}
                )
                print(member_id, "enrolled")
            finally:
                db.close()
    finally:
        manager.close()


if __name__ == "__main__":
    enroll()
