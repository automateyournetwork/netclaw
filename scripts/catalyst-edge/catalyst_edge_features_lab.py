#!/usr/bin/env python3
"""Run the spec 9000 feature stages (scripts/catalyst-edge/lab_stages/*.py) on the Catalyst 9300 by direct CLI, in order (LAB MODE, never a reload).

    python3 scripts/catalyst-edge/catalyst_edge_features_lab.py --dry-run             # print every stage, touch nothing
    python3 scripts/catalyst-edge/catalyst_edge_features_lab.py                       # all stages by `order`, stop at the first failed check
    python3 scripts/catalyst-edge/catalyst_edge_features_lab.py --only monitoring     # one stage (its `needs` are verified read-only first)
    python3 scripts/catalyst-edge/catalyst_edge_features_lab.py --from qos            # that stage onward
    python3 scripts/catalyst-edge/catalyst_edge_features_lab.py --verify              # read-only: run every check, change nothing
    python3 scripts/catalyst-edge/catalyst_edge_features_lab.py --rollback monitoring # apply the stage's rollback lines, verify absence, write memory

Each stage: config -> wait -> read-only checks -> `write memory` ONLY if every check passed. Stops at the first failure (nothing saved).
Stage shape: see scripts/catalyst-edge/lab_stages/__init__.py; a malformed stage aborts loudly (exit 2) before anything is sent. Secrets are <C9K_*>
placeholders filled from the private env at apply time and never printed. The driver never issues reload/erase/format and never issues
app-hosting commands (IOx has ONE manager: that is the install/rebuild scripts' job). Exit: 0 ok, 1 failed check, 2 malformed/refused.
"""
from __future__ import annotations
import argparse, importlib.util, os, re, stat, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]   # scripts/, where catalyst_edge.py lives
sys.path.insert(0, str(HERE))

REQUIRED = {"name": str, "order": int, "wait": int, "config": list, "checks": list, "rollback": list, "needs": list}
OPTIONAL = {"audit": list, "best_effort": list, "soft_checks": list, "rollback_checks": list, "notes": list}
FORBIDDEN = re.compile(r"^\s*(reload|write\s+erase|erase\b|format\b|delete\b|app-hosting\b|install\s+(add|activate|remove)|license\s+smart\s+deregister)", re.I)
PLACEHOLDER = re.compile(r"<(C9K_[A-Z0-9_]+)>")
STAGES_DIR = Path(__file__).resolve().parent / "lab_stages"


class StageError(Exception):
    pass


def _triples(stage, key):
    for t in stage.get(key, []):
        if not (isinstance(t, (tuple, list)) and len(t) == 3 and all(isinstance(x, str) for x in t)):
            raise StageError(f"{stage['name']}: {key} entries must be (show command, regex, proof) strings: {t!r}")
        try:
            re.compile(t[1])
        except re.error as e:
            raise StageError(f"{stage['name']}: bad regex in {key}: {e}")
        if FORBIDDEN.match(t[0]) or not t[0].lstrip().lower().startswith("show"):
            raise StageError(f"{stage['name']}: {key} command must be a read-only show: {t[0]!r}")


def validate(stage, where="stage"):
    if not isinstance(stage, dict):
        raise StageError(f"{where}: STAGE is not a dict")
    for k, typ in REQUIRED.items():
        if k not in stage or not isinstance(stage[k], typ) or isinstance(stage[k], bool):
            raise StageError(f"{where}: missing or wrong type for '{k}' (need {typ.__name__})")
    for k, typ in OPTIONAL.items():
        if k in stage and not isinstance(stage[k], typ):
            raise StageError(f"{where}: wrong type for '{k}'")
    n = stage["name"]
    if not re.fullmatch(r"[a-z][a-z0-9_-]*", n):
        raise StageError(f"{where}: bad stage name {n!r}")
    if stage["wait"] < 0:
        raise StageError(f"{n}: wait must be >= 0")
    if not stage["checks"]:
        raise StageError(f"{n}: a stage needs at least one check")
    for key in ("config", "rollback", "best_effort", "audit", "needs", "notes"):
        if not all(isinstance(x, str) for x in stage.get(key, [])):
            raise StageError(f"{n}: '{key}' must be a list of strings")
    for key in ("config", "rollback", "best_effort"):
        for line in stage.get(key, []):
            if FORBIDDEN.match(line):
                raise StageError(f"{n}: refusing forbidden line in {key}: {line.split()[0]}")
    for cmd in stage.get("audit", []):
        if not cmd.lstrip().lower().startswith("show"):
            raise StageError(f"{n}: audit commands must be show commands")
    for key in ("checks", "soft_checks", "rollback_checks"):
        _triples(stage, key)
    return stage


def discover(stages_dir=None, env=None):
    """Load every stage module, validate it, return stages sorted by order. Fails loudly on any malformed stage or bad `needs`."""
    d = Path(stages_dir or STAGES_DIR)
    stages = []
    for f in sorted(d.glob("*.py")):
        if f.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"lab_stage_{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
            stage = mod.build(env or {}) if hasattr(mod, "build") else getattr(mod, "STAGE")
        except StageError:
            raise
        except Exception as e:
            raise StageError(f"{f.name}: cannot load stage: {type(e).__name__}: {e}")
        stages.append(validate(stage, f.name))
    names = [s["name"] for s in stages]
    if len(set(names)) != len(names):
        raise StageError("duplicate stage names")
    stages.sort(key=lambda s: (s["order"], s["name"]))
    byname = {s["name"]: s for s in stages}
    for s in stages:
        for need in s["needs"]:
            if need not in byname:
                raise StageError(f"{s['name']}: needs unknown stage '{need}'")
            if byname[need]["order"] >= s["order"]:
                raise StageError(f"{s['name']}: needs '{need}' which does not run earlier")
    return stages


def render(line, env):
    """Fill <C9K_*> placeholders from the env; an unset one is an error (never guess a secret)."""
    def sub(m):
        v = env.get(m.group(1), "")
        if not v:
            raise StageError(f"secret {m.group(1)} is not set")
        return v
    return PLACEHOLDER.sub(sub, line)


def _secrets(env, stage):
    names = {m for key in ("config", "best_effort") for l in stage.get(key, []) for m in PLACEHOLDER.findall(l)}
    return [env[n] for n in names if env.get(n)]


def _redact(text, secrets):
    for s in secrets:
        text = text.replace(s, "****")
    return text


def _rejected(out):
    return [l for l in out.splitlines() if "% " in l or "Invalid input" in l]


def check(cli, checks):
    return [(proof, bool(re.search(rx, cli.run(cmd, 4), re.M | re.I))) for cmd, rx, proof in checks]


def absent(cli, checks):
    return [(proof, not re.search(rx, cli.run(cmd, 4), re.M | re.I)) for cmd, rx, proof in checks]


def fallback_absence(st):
    """No rollback_checks given: the stage's own top-level config lines (no secrets) must be gone from the running config."""
    lines = [l for l in st["config"] if l == l.lstrip() and not PLACEHOLDER.search(l)][:40]
    return [(f"show running-config | include ^{re.escape(l)}$", rf"^{re.escape(l)}\s*$", f"'{l}' removed") for l in lines]


def verify_stage(cli, st, say=print):
    ok = True
    for proof, good in check(cli, st["checks"]):
        say(f"[{st['name']}] {'ok  ' if good else 'FAIL'} {proof}"); ok &= good
    for proof, good in check(cli, st.get("soft_checks", [])):
        say(f"[{st['name']}] {'ok  ' if good else 'warn'} {proof}")
    return ok


def run_stage(cli, st, env, sleep=time.sleep, say=print):
    n, secrets = st["name"], _secrets(env, st)
    for note in st.get("notes", []):
        say(f"[{n}] note: {note}")
    for cmd in st.get("audit", []):
        say(f"[{n}] audit {cmd}:\n" + "\n".join("    " + l for l in cli.run(cmd, 3).splitlines()[-25:]))
    try:
        lines = [render(l, env) for l in st["config"]]
    except StageError as e:
        say(f"[{n}] FAILED: {e}"); return False
    say(f"[{n}] applying {len(lines)} lines (+{len(st.get('best_effort', []))} best-effort)")
    bad = _rejected(cli.config(lines, 1.0))
    if bad:
        say(f"[{n}] FAILED: switch rejected: {_redact(bad[0], secrets)[:100]}"); return False
    for line in st.get("best_effort", []):
        rej = _rejected(cli.config([render(line, env)], 1.0))
        say(f"[{n}] warn: best-effort line rejected (unsupported here): {line}" if rej else f"[{n}] accepted: {line}")
    sleep(st["wait"])
    if not verify_stage(cli, st, say):
        say(f"[{n}] checks failed: NOT saving. Investigate with show commands; roll back with --rollback {n} if needed."); return False
    cli.run("write memory", 6)
    say(f"[{n}] saved (write memory)")
    return True


def rollback_stage(cli, st, env, sleep=time.sleep, say=print):
    n = st["name"]
    if not st["rollback"]:
        say(f"[{n}] nothing to roll back"); return True
    say(f"[{n}] rolling back {len(st['rollback'])} lines")
    # one line at a time: a 'no' for something never configured may be rejected and must not stop the rest
    for line in st["rollback"]:
        cli.config([line], 1.0)
    sleep(min(st["wait"], 5))
    res = absent(cli, st.get("rollback_checks") or fallback_absence(st))
    for proof, ok in res:
        say(f"[{n}]   {'ok  ' if ok else 'FAIL'} {proof}")
    if not all(ok for _, ok in res):
        say(f"[{n}] rollback incomplete: NOT saving."); return False
    cli.run("write memory", 6)
    say(f"[{n}] rolled back and saved")
    return True


def show_dry(st, say=print):
    say(f"== {st['name']} (order {st['order']}, wait {st['wait']}s, needs {st['needs'] or '-'})")
    for n in st.get("notes", []):
        say(f"  NOTE: {n}")
    for l in st["config"]:
        say("  " + l)
    for l in st.get("best_effort", []):
        say(f"  {l}    (best-effort)")
    for _, _, p in st["checks"]:
        say(f"  check: {p}")
    for _, _, p in st.get("soft_checks", []):
        say(f"  soft check: {p}")
    say("  rollback: " + "; ".join(st["rollback"]))


def load_env_lenient(path):
    env = dict(os.environ)
    p = Path(path)
    if p.exists():
        if p.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
            raise StageError(f"{path} is readable by group/others; run chmod 600 {path}")
        for line in p.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return env


def main(argv=None, cli=None, env=None, stages_dir=None, sleep=time.sleep, say=print):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--only"); ap.add_argument("--from", dest="start")
    ap.add_argument("--verify", action="store_true", help="read-only: run every check, change nothing")
    ap.add_argument("--rollback", metavar="NAME", help="apply that stage's rollback lines, then verify absence")
    a = ap.parse_args(argv)
    try:
        env = env if env is not None else load_env_lenient(HERE.parent / ".env")
        stages = discover(stages_dir, env)
    except StageError as e:
        say(f"REFUSED: {e}"); return 2
    byname = {s["name"]: s for s in stages}
    for opt in (a.only, a.start, a.rollback):
        if opt and opt not in byname:
            say(f"REFUSED: unknown stage '{opt}' (have: {', '.join(byname)})"); return 2
    sel = [byname[a.only]] if a.only else stages[[s["name"] for s in stages].index(a.start):] if a.start else stages
    if a.dry_run:
        for s in sel:
            show_dry(s, say)
        return 0
    own = cli is None
    if own:
        import catalyst_edge as ce
        cli = ce.Cli(ce.load_env(str(HERE.parent / ".env")))
    try:
        if a.rollback:
            dependants = [s["name"] for s in stages if a.rollback in s["needs"]]
            if dependants:
                say(f"REFUSED: {', '.join(dependants)} need '{a.rollback}'; roll those back first"); return 2
            return 0 if rollback_stage(cli, byname[a.rollback], env, sleep, say) else 1
        if a.verify:
            allok = True
            for s in sel:
                allok &= verify_stage(cli, s, say)
            return 0 if allok else 1
        passed = set()
        for s in sel:
            for need in s["needs"]:
                if need in passed:
                    continue
                if not check_ok(cli, byname[need]):    # not run in this invocation: prove it read-only now
                    say(f"REFUSED: [{s['name']}] needs '{need}', which has not passed in this run and does not verify now"); return 2
                passed.add(need)
            if not run_stage(cli, s, env, sleep, say):
                return 1
            passed.add(s["name"])
        return 0
    finally:
        if own:
            cli.close()


def check_ok(cli, st):
    return all(ok for _, ok in check(cli, st["checks"]))


if __name__ == "__main__":
    sys.exit(main())
