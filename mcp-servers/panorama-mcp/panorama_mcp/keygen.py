"""Turn a Panorama password into a PAN-OS API key, and store only the key.

    python3 mcp-servers/panorama-mcp/keygen.py <username> [--host https://panorama.example.com]
                                               [--ca /path/to/ca.pem] [--env-file ~/.openclaw/.env]

Run it yourself, in your own terminal: the password is read at a hidden prompt (getpass), sent once
to Panorama by POST (so it isn't in a URL or Panorama's access log), and then forgotten. The key is
stored as PANORAMA_API_KEY through NetClaw's private env writer (scripts/write-env.py: stdin, 0600)
and is never printed. The key is then checked with one read-only 'show system info'.

The address comes from --host, or PANORAMA_HOST in the env file; the CA from --ca, or
PANORAMA_CA_BUNDLE in the env file. The key inherits the account's rights and stops working if
that account's password changes: rerun this then. This is the only place that ever sends a password
or uses POST; the MCP server never calls it.
"""
import argparse
import getpass
import os
import subprocess
import sys

import requests
from defusedxml import ElementTree as DET

from ._compat import clean
from .panos import Panorama, PanError, xml_cmd

WRITER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "scripts", "write-env.py")
DEFAULT_ENV = os.environ.get("OPENCLAW_ENV") or os.path.expanduser("~/.openclaw/.env")


def _read_env(path):
    """Values of the env file, read as data (never sourced)."""
    vals = {}
    if os.path.exists(path):
        with open(path) as f:
            for ln in f.read().splitlines():
                if "=" in ln and not ln.lstrip().startswith("#"):
                    k, v = ln.split("=", 1)
                    vals[k.strip().removeprefix("export ").strip()] = clean(v)
    return vals


def _store(path, key, value):
    """One assignment through NetClaw's private env writer; the value goes on stdin, never in argv."""
    subprocess.run([sys.executable, os.path.abspath(WRITER), path, key], input=value, text=True, check=True,
                   stdout=subprocess.DEVNULL)


def main(argv=None):
    p = argparse.ArgumentParser(prog="keygen.py", description=__doc__.split("\n\n")[0])
    p.add_argument("username")
    p.add_argument("--env-file", default=DEFAULT_ENV)
    p.add_argument("--host")
    p.add_argument("--ca")
    a = p.parse_args(argv)

    env = _read_env(a.env_file)
    host = clean(a.host or env.get("PANORAMA_HOST") or env.get("PANOS_HOSTNAME") or "").rstrip("/")
    if not host:
        print("no Panorama address: give --host https://<panorama>, or set PANORAMA_HOST in the env file",
              file=sys.stderr)
        return 1
    if not host.startswith("http"):
        host = "https://" + host
    ca = clean(a.ca or env.get("PANORAMA_CA_BUNDLE") or "")
    verify = ca if ca and os.path.exists(ca) else True
    if ca and verify is True:
        print(f"warning: CA bundle {ca} not found here; using the system CAs", file=sys.stderr)

    password = getpass.getpass(f"Panorama password for {a.username} (not shown, not stored): ")
    if not password:
        print("no password given; nothing changed", file=sys.stderr)
        return 1
    try:
        r = requests.post(host + "/api/", data={"type": "keygen", "user": a.username, "password": password},
                          verify=verify, timeout=(10, 30), allow_redirects=False)
    except requests.RequestException as e:
        print(f"cannot reach {host}: {e}", file=sys.stderr)
        return 2
    finally:
        password = None   # noqa: F841  (drop the reference as soon as it's sent)
    try:
        root = DET.fromstring(r.content)
        key = (root.findtext("result/key") or "").strip()
    except Exception:
        root, key = None, ""
    if r.status_code != 200 or not key:
        why = " ".join(t.strip() for t in root.itertext() if t.strip())[:200] if root is not None else r.reason
        print(f"Panorama refused the key request (HTTP {r.status_code}): {why}. Nothing changed.", file=sys.stderr)
        return 3

    try:
        _store(a.env_file, "PANORAMA_HOST", host)
        _store(a.env_file, "PANORAMA_API_KEY", key)
        if ca and not env.get("PANORAMA_CA_BUNDLE"):
            _store(a.env_file, "PANORAMA_CA_BUNDLE", ca)
    except (OSError, subprocess.CalledProcessError):
        print(f"could not write {a.env_file}; nothing was displayed", file=sys.stderr)
        return 5
    print(f"Key stored in {a.env_file} (600); it was not displayed.")
    try:
        info = Panorama(host, key, verify).op(xml_cmd("show", "system", "info"))
        print(f"Checked: {info.findtext('system/hostname')} PAN-OS {info.findtext('system/sw-version')}, "
              f"model {info.findtext('system/model')}.")
    except PanError as e:
        print(f"The key was stored, but the check call failed: {e}", file=sys.stderr)
        if e.status == 403:
            print("The key itself is valid; ask for the role's XML API permissions (see README).", file=sys.stderr)
        return 4
    return 0

if __name__ == "__main__":
    sys.exit(main())
