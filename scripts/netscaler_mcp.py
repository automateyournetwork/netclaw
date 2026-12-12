#!/usr/bin/env python3
"""Operate the official NetScaler MCP server container for NetClaw (spec 218, issue #399).

Stdlib only. Subcommands:

  policy       print the NetScaler CLI for the dedicated read-only NITRO account
  set-secret   store NETSCALER_NITRO_PASSWORD or NETSCALER_MCP_TOKEN from stdin (0600, never argv)
  tls-init     create a private CA and a loopback server certificate for the container's HTTPS
  up           run the pinned upstream image: loopback-only, HTTPS, verified NITRO TLS, memory cap
  down         stop and remove the container
  status       container state and the image digest it runs
  diagnose     offline configuration checks (no network, no secrets printed)

The upstream image (Tech Preview) has NO authentication unless OAuth is set,
no read-only mode, and its defaults are nsroot, NITRO certificate validation
off and a 0.0.0.0 bind. Every one of those defaults is overridden here, and the
container is published on 127.0.0.1 only. Only the netscaler-mcp proxy, never
this container, is registered with OpenClaw.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ("docker.io/netscaler/netscaler-mcp-server@sha256:"
         "51fd2729cb8cfc83cf935ad6c95105b1ba330b9182c39fd89a14a711a63889a5")
IMAGE_NOTE = "tech-preview, version label 0.1.0, built 2026-07-24, linux/amd64 only"
CONTAINER = "netclaw-netscaler-mcp"
SECRETS = ("NETSCALER_NITRO_PASSWORD", "NETSCALER_MCP_TOKEN")
FORBIDDEN_USERS = {"nsroot", "root"}
HOST = re.compile(r"[A-Za-z0-9.-]{1,253}\Z")
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,62}\Z")

POLICY_TEMPLATE = """\
# NetClaw read-only NITRO account for the NetScaler MCP integration (spec 218).
# Run on the HA PRIMARY with a superuser session; HA sync copies it to the secondary.
# Never give NetClaw nsroot. The password is typed at the prompt, not on this line.

add system cmdPolicy {policy} ALLOW "(^show\\s+(?!system)(?!ns\\s+ns\\.conf)(?!ns\\s+runningConfig)(?!gslb\\s+runningConfig)(?!techsupport).*)|(^stat\\s+.*)"
add system cmdPolicy {policy}-deny DENY "(^shell.*)|(^(set|unset|add|rm|bind|unbind|enable|disable|save|clear|reboot|shutdown|force|sync|import|export|update|apply|create|link|unlink|install|kill|reset|restart|send|start|stop)\\s+.*)|(^show\\s+(system|ns\\s+ns\\.conf|ns\\s+runningConfig|gslb\\s+runningConfig|techsupport).*)"
add system user {user} -externalAuth DISABLED -timeout 900 -maxsession 4
# (the CLI prompts for the new password; do not put it on the command line)
bind system user {user} {policy}-deny 10
bind system user {user} {policy} 20

# Verify (the second command must fail with an authorization error):
#   ssh {user}@<nsip> "show ns version"          -> allowed
#   ssh {user}@<nsip> "add lb vserver t HTTP"     -> must be refused
#   show system user {user}                        (from a superuser session)
#
# Why not the built-in read-only policy alone: it is documented as all show
# commands except show ns runningConfig, show ns ns.conf and the show commands of
# the system group, plus stat. It still allows show gslb runningConfig and
# show techsupport, and it is a single ALLOW rule with no explicit DENY, so an
# additional policy bound later at a higher priority could widen it silently.
# The pair above pins the scope and adds an explicit, higher-priority DENY.
"""


def load_env(env_file: Path):
    spec = importlib.util.spec_from_file_location("netclaw_write_env", ROOT / "scripts/write-env.py")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    values = helper.values(env_file.read_text()) if env_file.is_file() else {}
    merged = {k: v for k, v in values.items() if not str(v).startswith("${")}
    merged.update({k: v for k, v in os.environ.items() if k.startswith(("NETSCALER_", "SERVICENOW_"))})
    return merged, helper


def default_env_file() -> Path:
    return Path(os.environ.get("NETCLAW_ENV_FILE", str(Path.home() / ".openclaw/.env")))


def secret_file(env) -> Path:
    return (Path(env.get("NETSCALER_MCP_TLS_DIR") or Path.home() / ".openclaw/netscaler/tls").expanduser().parent
            / "nitro-password")


def tls_dir(env) -> Path:
    return Path(env.get("NETSCALER_MCP_TLS_DIR") or Path.home() / ".openclaw/netscaler/tls").expanduser()


def problems(env, lab: bool = False, mcp_http: bool = False) -> list[str]:
    """Every reason the container must not start. Empty list means ready."""
    found = []
    nsip = env.get("NETSCALER_NSIP", "")
    if not nsip or not HOST.match(nsip):
        found.append("NETSCALER_NSIP must be the appliance management IP or host name (no scheme, no port)")
    user = env.get("NETSCALER_NITRO_USER", "")
    if not user or not NAME.match(user):
        found.append("NETSCALER_NITRO_USER must name the dedicated read-only NITRO account (see: policy)")
    elif user.lower() in FORBIDDEN_USERS:
        found.append(f"NETSCALER_NITRO_USER={user} is refused: NetClaw never uses nsroot/root; create a dedicated account")
    if not env.get("NETSCALER_NITRO_PASSWORD"):
        found.append("NETSCALER_NITRO_PASSWORD is not set (scripts/netscaler-mcp.sh set-secret NETSCALER_NITRO_PASSWORD)")
    protocol = (env.get("NETSCALER_NITRO_PROTOCOL") or "https").lower()
    if protocol not in ("https", "http"):
        found.append("NETSCALER_NITRO_PROTOCOL must be https")
    elif protocol == "http" and not lab:
        found.append("NETSCALER_NITRO_PROTOCOL=http sends the NITRO password in clear text; lab only (--lab-insecure)")
    port = env.get("NETSCALER_NITRO_PORT") or ("443" if protocol == "https" else "80")
    if not port.isdecimal() or not 0 < int(port) < 65536:
        found.append("NETSCALER_NITRO_PORT must be a TCP port")
    ca = env.get("NETSCALER_NITRO_CA_BUNDLE", "")
    if protocol == "https" and not lab:
        if not ca:
            found.append("NETSCALER_NITRO_CA_BUNDLE is required: the upstream verifies the appliance certificate ONLY "
                         "when a CA file is mounted (NS_ENABLE_CERT_VALIDATION alone does not verify)")
        elif not Path(ca).expanduser().is_file():
            found.append("NETSCALER_NITRO_CA_BUNDLE does not name a readable PEM file")
    image = env.get("NETSCALER_MCP_IMAGE") or IMAGE
    if "@sha256:" not in image:
        found.append("NETSCALER_MCP_IMAGE must be pinned by digest (name@sha256:...), not a tag")
    mport = env.get("NETSCALER_MCP_PORT") or "10443"
    if not mport.isdecimal() or not 1024 <= int(mport) < 65536:
        found.append("NETSCALER_MCP_PORT must be a TCP port from 1024 to 65535")
    if mcp_http and not lab:
        found.append("--mcp-http (plain HTTP between NetClaw and the container) requires --lab-insecure")
    if not mcp_http:
        certs = tls_dir(env)
        if not (certs / "server.crt").is_file() or not (certs / "server.key").is_file():
            found.append(f"no server certificate in {certs}; run: scripts/netscaler-mcp.sh tls-init")
    url = env.get("NETSCALER_MCP_URL") or "https://127.0.0.1:10443/mcp"
    if mcp_http and not url.startswith("http://127.0.0.1:"):
        found.append("with --mcp-http set NETSCALER_MCP_URL=http://127.0.0.1:<port>/mcp and NETSCALER_LAB_INSECURE=true")
    if not mcp_http and not url.startswith("https://"):
        found.append("NETSCALER_MCP_URL must be https://127.0.0.1:<port>/mcp")
    return found


def docker_args(env, lab=False, mcp_http=False, network=None, name=CONTAINER) -> list[str]:
    protocol = (env.get("NETSCALER_NITRO_PROTOCOL") or "https").lower()
    mport = env.get("NETSCALER_MCP_PORT") or "10443"
    memory = env.get("NETSCALER_MCP_MEMORY") or "1g"
    args = ["docker", "run", "-d", "--name", name, "--restart", "unless-stopped", "--platform", "linux/amd64",
            "--memory", memory, "--memory-swap", memory, "--cpus", "1", "--pids-limit", "256",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--read-only", "--tmpfs", "/tmp:rw,size=64m",
            "-p", f"127.0.0.1:{mport}:10000",
            "-e", "NS_IP", "-e", "NS_PORT", "-e", "NS_PROTOCOL", "-e", "NS_USERNAME",
            # The NITRO password is mounted as a 0600 file and exported only inside the
            # container, so it is neither in argv nor in `docker inspect`.
            "-v", f"{secret_file(env)}:/run/secrets/nitro_password:ro",
            "-e", "MCP_SERVER_HOST=0.0.0.0", "-e", "MCP_SERVER_PORT=10000", "-e", "TOOL_MODE=discovery",
            "-e", "LOG_LEVEL=INFO"]
    if os.name == "posix" and hasattr(os, "getuid"):
        args += ["--user", f"{os.getuid()}:{os.getgid()}"]
    if network:
        args += ["--network", network]
    ca = env.get("NETSCALER_NITRO_CA_BUNDLE", "")
    if protocol == "https" and ca:
        args += ["-v", f"{Path(ca).expanduser().resolve()}:/app/certs/nitro-ca.pem:ro",
                 "-e", "NS_ENABLE_CERT_VALIDATION=true", "-e", "NS_CACERT_PATH=/app/certs/nitro-ca.pem"]
    else:
        args += ["-e", "NS_ENABLE_CERT_VALIDATION=false"]
    if mcp_http:
        args += ["-e", "MCP_SERVER_PROTOCOL=http"]
    else:
        certs = tls_dir(env).resolve()
        args += ["-v", f"{certs / 'server.crt'}:/app/certs/server.crt:ro",
                 "-v", f"{certs / 'server.key'}:/app/certs/server.key:ro",
                 "-e", "MCP_SERVER_PROTOCOL=https"]
    for key, target in (("NETSCALER_MCP_OAUTH_ISSUER", "MCP_NS_OAUTH_ISSUER"), ("NETSCALER_MCP_JWKS_URI", "MCP_NS_JWKS_URI")):
        if env.get(key):
            args += ["-e", f"{target}={env[key]}"]
    args.append(env.get("NETSCALER_MCP_IMAGE") or IMAGE)
    args += ["/bin/sh", "-c", 'NS_PASSWORD="$(cat /run/secrets/nitro_password)"; export NS_PASSWORD; '
             "exec python -m netscaler_adc_mcp.server"]
    return args


def child_env(env) -> dict:
    protocol = (env.get("NETSCALER_NITRO_PROTOCOL") or "https").lower()
    out = {k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG") if k in os.environ}
    out.update({"NS_IP": env.get("NETSCALER_NSIP", ""), "NS_PROTOCOL": protocol,
                "NS_PORT": env.get("NETSCALER_NITRO_PORT") or ("443" if protocol == "https" else "80"),
                "NS_USERNAME": env.get("NETSCALER_NITRO_USER", "")})
    return out


def cmd_policy(a, env, helper):
    for value, label in ((a.user, "--user"), (a.policy, "--policy")):
        if not NAME.match(value) or value.lower() in FORBIDDEN_USERS:
            print(f"invalid {label}", file=sys.stderr)
            return 2
    print(POLICY_TEMPLATE.format(user=a.user, policy=a.policy), end="")
    return 0


def cmd_set_secret(a, env, helper):
    if a.key not in SECRETS:
        print(f"set-secret accepts only {', '.join(SECRETS)}", file=sys.stderr)
        return 2
    if sys.stdin.isatty():
        import getpass
        value = getpass.getpass(f"{a.key}: ")
    else:
        value = sys.stdin.read().rstrip("\r\n")
    if not value or any(c in value for c in "\r\n\0"):
        print("refused: empty or multi-line value", file=sys.stderr)
        return 2
    helper.update(a.env_file, a.key, value)
    print(f"{a.key} stored in {a.env_file} (mode 0600). The value was not printed.")
    return 0


def cmd_tls_init(a, env, helper):
    openssl = shutil.which("openssl")
    if not openssl:
        print("openssl is required for tls-init", file=sys.stderr)
        return 2
    target = tls_dir(env)
    if (target / "server.crt").exists() and not a.force:
        print(f"{target} already holds a certificate; use --force to replace it")
        return 0
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(target, 0o700)
    with tempfile.TemporaryDirectory() as tmp:
        ext = Path(tmp) / "ext.cnf"
        ext.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                       "extendedKeyUsage=serverAuth\nsubjectAltName=IP:127.0.0.1,IP:::1,DNS:localhost\n"
                       "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n")
        ca_ext = Path(tmp) / "ca.cnf"
        ca_ext.write_text("basicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,keyCertSign,cRLSign\n"
                          "subjectKeyIdentifier=hash\n")
        steps = [
            [openssl, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(target / "ca.key")],
            [openssl, "req", "-x509", "-new", "-key", str(target / "ca.key"), "-sha256", "-days", "825",
             "-subj", "/CN=NetClaw NetScaler MCP local CA", "-out", str(target / "ca.pem"),
             "-extensions", "v3_ca", "-config", str(_req_config(tmp))],
            [openssl, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(target / "server.key")],
            [openssl, "req", "-new", "-key", str(target / "server.key"), "-subj", "/CN=127.0.0.1",
             "-out", str(Path(tmp) / "server.csr")],
            [openssl, "x509", "-req", "-in", str(Path(tmp) / "server.csr"), "-CA", str(target / "ca.pem"),
             "-CAkey", str(target / "ca.key"), "-CAcreateserial", "-days", "397", "-sha256",
             "-extfile", str(ext), "-out", str(target / "server.crt")],
        ]
        for step in steps:
            result = subprocess.run(step, capture_output=True, text=True)
            if result.returncode:
                print(f"openssl failed: {' '.join(step[:2])}", file=sys.stderr)
                return 1
    for name in ("ca.key", "server.key"):
        os.chmod(target / name, 0o600)
    for name in ("ca.pem", "server.crt"):
        os.chmod(target / name, 0o644)
    (target / "ca.srl").unlink(missing_ok=True)
    print(f"Wrote {target}/ca.pem and server.crt/server.key for 127.0.0.1. The proxy trusts ca.pem by default.")
    return 0


def _req_config(tmp) -> Path:
    path = Path(tmp) / "req.cnf"
    path.write_text("[req]\ndistinguished_name=dn\n[dn]\n[v3_ca]\nbasicConstraints=critical,CA:TRUE,pathlen:0\n"
                    "keyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n")
    return path


def cmd_up(a, env, helper):
    found = problems(env, a.lab_insecure, a.mcp_http)
    if found:
        print("Refusing to start the NetScaler MCP container:", file=sys.stderr)
        for item in found:
            print(f"  - {item}", file=sys.stderr)
        return 2
    args = docker_args(env, a.lab_insecure, a.mcp_http, a.network, a.name)
    if a.dry_run:
        print(" ".join(args))
        return 0
    # Same private writer as .env: atomic, 0600, refuses symlinks.
    helper.write_private(secret_file(env), env["NETSCALER_NITRO_PASSWORD"])
    if a.lab_insecure:
        print("WARNING: --lab-insecure: NITRO certificate verification may be off. Lab only.", file=sys.stderr)
    result = subprocess.run(args, env=child_env(env), capture_output=True, text=True)
    if result.returncode:
        print(f"docker run failed (exit {result.returncode}): {result.stderr.strip()[-400:]}", file=sys.stderr)
        return result.returncode
    print(f"Started {a.name} ({IMAGE_NOTE}) on 127.0.0.1:{env.get('NETSCALER_MCP_PORT') or '10443'}.")
    return 0


def cmd_down(a, env, helper):
    result = subprocess.run(["docker", "rm", "-f", a.name], capture_output=True, text=True)
    secret_file(env).unlink(missing_ok=True)
    print(f"{a.name} removed" if result.returncode == 0 else f"{a.name} not running")
    return 0


def cmd_status(a, env, helper):
    result = subprocess.run(["docker", "inspect", "--format",
                             "{{.State.Status}} {{.Config.Image}} {{json .HostConfig.PortBindings}}", a.name],
                            capture_output=True, text=True)
    if result.returncode:
        print(f"{a.name}: not present")
        return 1
    print(f"{a.name}: {result.stdout.strip()}")
    return 0


def cmd_diagnose(a, env, helper):
    found = problems(env, a.lab_insecure, a.mcp_http)
    checks = {
        "image pinned by digest": "@sha256:" in (env.get("NETSCALER_MCP_IMAGE") or IMAGE),
        "NITRO account is not nsroot": (env.get("NETSCALER_NITRO_USER") or "nsroot").lower() not in FORBIDDEN_USERS,
        "NITRO password stored": bool(env.get("NETSCALER_NITRO_PASSWORD")),
        "writes enabled": (env.get("NETSCALER_ALLOW_WRITES") or "").lower() in ("1", "true", "yes", "on"),
    }
    for label, ok in checks.items():
        print(f"{'yes' if ok else 'no ':>3}  {label}")
    for item in found:
        print(f"FIX  {item}")
    print("ready" if not found else f"{len(found)} issue(s)")
    return 0 if not found else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="netscaler-mcp.sh", description=__doc__.split("\n")[0])
    parser.add_argument("--env-file", type=Path, default=default_env_file())
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("policy")
    p.add_argument("--user", default="netclaw_ro")
    p.add_argument("--policy", default="netclaw_readonly")
    s = sub.add_parser("set-secret")
    s.add_argument("key")
    t = sub.add_parser("tls-init")
    t.add_argument("--force", action="store_true")
    for name in ("up", "diagnose"):
        u = sub.add_parser(name)
        u.add_argument("--lab-insecure", action="store_true")
        u.add_argument("--mcp-http", action="store_true")
        if name == "up":
            u.add_argument("--dry-run", action="store_true")
            u.add_argument("--network")
            u.add_argument("--name", default=CONTAINER)
    for name in ("down", "status"):
        sub.add_parser(name).add_argument("--name", default=CONTAINER)
    if any(arg.startswith(("--password", "--token", "--secret")) for arg in (sys.argv[1:] if argv is None else argv)):
        print("secrets are read from stdin only", file=sys.stderr)
        return 2
    a = parser.parse_args(argv)
    env, helper = load_env(a.env_file)
    handler = {"policy": cmd_policy, "set-secret": cmd_set_secret, "tls-init": cmd_tls_init, "up": cmd_up,
               "down": cmd_down, "status": cmd_status, "diagnose": cmd_diagnose}[a.command]
    return handler(a, env, helper)


if __name__ == "__main__":
    sys.exit(main())
