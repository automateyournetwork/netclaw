#!/usr/bin/env python3
"""Install the reviewed Hermes source into a dedicated, owner-private environment."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
ROOT=Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--home',required=True)
    # Security-floor overrides (docs/DEPENDENCY-POLICY.md). Defaults come from
    # NETCLAW_DEP_OVERRIDES / NETCLAW_SECURITY_OVERRIDES; flags let a caller with a
    # scrubbed child environment forward them.
    parser.add_argument('--dep-overrides',default=None,help='operator override file (adds/replaces entries; "!name" removes)')
    parser.add_argument('--no-security-overrides',action='store_true',default=None,help='install upstream pins (warns)')
    args=parser.parse_args()
    os.umask(0o077)
    home=Path(args.home).resolve();base=home/'python-runtimes/hermes-hud-agent';base.mkdir(parents=True,exist_ok=True,mode=0o700)
    if base.is_symlink() or base.stat().st_mode & 0o077:raise ValueError('Private companion directory required')
    uv=shutil.which('uv')
    if not uv:raise ValueError('Install uv, then rerun the Hermes HUD component installer.')
    manifest=json.loads((ROOT/'config/hermes-hud-compatibility.json').read_text())
    source=base/'source';venv=base/'venv'
    def run(argv):subprocess.run(argv,check=True)
    if not source.exists():
        run(['git','clone','--depth','1','--branch',manifest['release'],'https://github.com/NousResearch/hermes-agent.git',str(source)])
    revision=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    if revision!=manifest['revision']:raise ValueError('Companion source differs from reviewed revision; preserve it and repair explicitly.')
    import sys
    sys.path.insert(0,str(ROOT/'mcp-servers/hermes-hud-mcp'))
    from policy import verify_source
    verify_source(source)
    if not (venv/'bin/python').exists():run([uv,'venv','--python','3.14',str(venv)])
    # Older uv builds can resolve "3.14" to a cached alpha interpreter. Such
    # environments may crash importing native dependencies without a traceback.
    qualified = subprocess.run([str(venv/'bin/python'), '-c',
        'import sys; sys.exit(0 if sys.version_info[:2] == (3, 14) and sys.version_info.releaselevel == "final" else 1)'])
    if qualified.returncode:
        raise ValueError('Hermes HUD requires a stable Python 3.14 interpreter. Update uv and preserve/move the existing companion venv before reinstalling; no owner files were replaced.')
    sys.path.insert(0,str(ROOT/'scripts/lib'))
    from security_overrides import uv_args
    pins=uv_args(ROOT,ROOT/'config/hermes-hud-agent-constraints.txt',user_file=args.dep_overrides,disabled=args.no_security_overrides)
    run([uv,'pip','install','--python',str(venv/'bin/python'),*pins,'-e',str(source)+'[mcp,anthropic]','aiohttp'])
    print('Private Hermes companion installed. Owner configuration was preserved. Launch with netclaw hud.')
if __name__=='__main__':main()
