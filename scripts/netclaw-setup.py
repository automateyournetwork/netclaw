#!/usr/bin/env python3
"""netclaw setup: one wizard for new NetClaw installations (spec 315).

Drafts, explains, reviews and applies a Claw Plan through the existing setup
engine, in-process. Nothing is applied without the terminal review for the
exact plan hash (`APPLY <hash12>`). See contracts/netclaw-setup-cli.md.

  netclaw setup                       ask the questions, then save / explain / review
  netclaw setup --plan FILE           validate, explain, then review and apply FILE
  netclaw setup validate FILE|REF     plan validation report
  netclaw setup explain FILE|REF      effects, ports, homes, installations left unchanged
  netclaw setup review REF            review and apply a saved draft
  netclaw setup drafts                list saved drafts
  netclaw setup resume RUN            resume a paused or interrupted run
  netclaw setup status [RUN]          run status, or the wizard's installations on this host
  netclaw setup verify RUN            rerun verification
  netclaw setup report RUN            redacted report
  netclaw setup cleanup RUN [--preview]
  netclaw setup existing [--json]     OpenClaw/Hermes/NetClaw installations found (read-only)

Add --json to print engine protocol events instead of text.
Exit codes: 0 ok, 2 invalid, 3 review refused, 4 paused, 5 failed, 6 unknown,
7 conflict, 8 configuration required or unverified.
"""
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys

# The wizard runs from the user's source checkout: leave it byte-for-byte as cloned.
sys.dont_write_bytecode = True

if sys.version_info < (3, 10):
    sys.stderr.write('netclaw setup needs Python 3.10 or newer; this is %d.%d. '
                     'Run it through scripts/netclaw, or set NETCLAW_PYTHON.\n' % sys.version_info[:2])
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))

from setup_schema import Invalid  # noqa: E402
from setup_state import Conflict  # noqa: E402
from setup_engine import ReviewRefused  # noqa: E402

PENDING = {'add': 'phase 6', 'remove': 'phase 6', 'assistant': 'phase 7'}
COMMANDS = ('validate', 'explain', 'review', 'drafts', 'resume', 'status', 'verify', 'report',
            'cleanup', 'existing', 'help') + tuple(PENDING)


def load_engine_cli():
    spec = importlib.util.spec_from_file_location('netclaw_setup_engine_cli', ROOT / 'scripts/setup-engine.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Output:
    """Engine events as JSON lines (--json) or short human text."""
    def __init__(self, as_json):
        self.as_json = as_json

    def __call__(self, value):
        if self.as_json:
            from setup_transport import emit
            emit(value)
            return
        sys.stdout.write(render(value) + '\n')
        sys.stdout.flush()


HINTS = {
    'source_origin_mismatch': ('\nThis checkout\'s origin remote is not the NetClaw repository. Expected '
                               'https://github.com/automateyournetwork/netclaw.git or '
                               'git@github.com:automateyournetwork/netclaw.git.'),
}


def unsafe_ancestors(path):
    """Folders the engine refuses to trust: other users can replace what is below them."""
    found = []
    for folder in [Path(path), *Path(path).parents]:
        try:
            info = os.stat(folder, follow_symlinks=False)
        except OSError:
            continue
        if info.st_uid not in (0, os.getuid()) or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX):
            found.append(folder)
    return found


def unsafe_parent_hint(checkout):
    shared = unsafe_ancestors(checkout)
    if not shared:
        return ('\nA folder above the install home is writable by other users or owned by someone else. '
                'Choose a home under your own home folder.')
    names = ' '.join(str(folder) for folder in shared)
    return ('\nOther users can change these folders above this checkout, so its code is not trusted: %s\n'
            'Fix with: chmod g-w,o-w %s  (or clone NetClaw under your home folder)' % (names, names))


def render(value, checkout=ROOT):
    if not isinstance(value, dict):
        return json.dumps(value, indent=2, ensure_ascii=False)
    if value.get('type') == 'error':
        code = value.get('code')
        hint = unsafe_parent_hint(checkout) if code == 'unsafe_parent' else HINTS.get(code, '')
        return 'Refused: ' + str(code) + hint
    if 'valid' in value and 'errors' in value:
        if value['valid']:
            text = 'Plan is valid (hash %s).' % str(value.get('hash'))[:12]
            if not value.get('applyReady'):
                text += ' Not ready to apply yet: unresolved choices remain.'
            return text
        lines = ['Plan is not valid:']
        lines += ['  %s: %s' % (e.get('pointer') or '/', e.get('code')) for e in value['errors']]
        return '\n'.join(lines)
    if 'runId' in value and 'effects' in value and 'state' in value:
        lines = ['Run %s: %s' % (value['runId'], value['state'])]
        lines += ['  %-13s %-34s %s' % (e.get('state'), e.get('id'), e.get('phase')) for e in value['effects']]
        return '\n'.join(lines)
    if value.get('protocol') == 1 and 'sequence' in value:
        if value.get('type') == 'phase':
            return '  %-13s started' % value.get('phase')
        if value.get('type') == 'outcome':
            return '  %-13s %s' % (value.get('phase'), value.get('state'))
        bits = [str(value.get('type'))] + [str(value[k]) for k in ('phase', 'effect', 'state', 'code') if k in value]
        return '  ' + ' '.join(bits)
    return json.dumps(value, indent=2, ensure_ascii=False)


class Setup:
    def __init__(self, as_json=False, state_root=None):
        self.out = Output(as_json)
        self.cli = load_engine_cli()
        self.cli.emit = self.out  # engine events go through our printer
        self.state_root = state_root

    # -- helpers ---------------------------------------------------------------
    def drafts(self):
        from setup_drafts import DraftStore
        return DraftStore(self.state_root)

    def validator(self):
        from setup_existing import observe
        from setup_plan import PlanValidator
        return PlanValidator(ROOT, existing=observe())

    def engine(self, args):
        return self.cli.run(args)

    def plan_from(self, target):
        """A FILE path or a draft REF, loaded and stale-checked."""
        from setup_drafts import REF
        if REF.fullmatch(target or ''):
            return self.drafts().load(target)[0]
        return None

    @staticmethod
    def absolute(target):
        # The engine's guarded reads refuse relative paths (`unsafe_path`).
        return str(Path(target).absolute())

    def note(self, text):
        sys.stderr.write(text + '\n')

    # -- commands --------------------------------------------------------------
    def validate(self, target, explain=False):
        plan = self.plan_from(target)
        if plan is None:
            return self.engine(['explain' if explain else 'validate', '--plan', self.absolute(target)])
        validator = self.validator()
        report = validator.inspect(plan)
        self.out(validator.explain(plan) if explain and report['valid'] else report)
        return 0 if report['valid'] else 2

    def apply_file(self, path):
        path = self.absolute(path)
        code = self.validate(path, explain=True)
        if code:
            return code
        return self.engine(['apply', '--plan', path])

    def review(self, ref):
        store = self.drafts()
        plan, _ = store.load(ref)
        report = self.validator().inspect(plan)
        if not report['applyReady']:
            self.out(report)
            return 2
        result, code = self.cli.apply_plan(plan)
        store.mark_reviewed(ref, result['runId'])
        return code

    def list_drafts(self):
        records = self.drafts().list()
        if self.out.as_json:
            self.out({'drafts': records})
        elif not records:
            print('No saved drafts.')
        else:
            for r in records:
                print('%s  %s  %-9s %s' % (r['ref'], r['createdAt'][:19], r['origin'],
                                          'applied in ' + r['reviewedRunId'] if r.get('reviewedRunId') else 'not applied'))
        return 0

    def resume(self, run_id):
        from setup_engine import Engine
        plan = Engine(ROOT, state_root=self.state_root)._state(create=False).load(run_id)['plan']
        return self.cli.apply_plan(plan, run_id=run_id)[1]

    def status(self, run_id=None):
        if run_id:
            return self.engine(['status', '--run-id', run_id])
        from setup_existing import observe
        mine = [r for r in observe() if r['kind'] == 'netclaw-engine']
        if self.out.as_json:
            self.out({'installations': mine})
        elif not mine:
            print('No installations made by netclaw setup on this host.')
        else:
            for r in mine:
                print('%s  %s' % (r['home'], ', '.join('%d-%d' % (b['start'], b['end']) for b in r['reservedPorts'])))
        return 0

    def existing(self):
        from setup_existing import observe, summary
        records = observe()
        if self.out.as_json:
            self.out({'installations': records})
        else:
            print(summary(records) or 'No existing OpenClaw, Hermes or NetClaw installation found.')
        return 0

    def interactive(self):
        from setup_cli import build_draft
        from setup_transport import TerminalSession
        session = TerminalSession()  # refuses without a controlling terminal
        try:
            plan, report = build_draft(session)
            tty = session.tty
            while True:
                ready = report['valid'] and report['applyReady']
                choices = 's) save draft  e) explain  ' + ('r) review and apply  ' if ready else '') + 'q) quit'
                if not report['valid']:
                    tty.write(render(report) + '\n')
                elif not ready:
                    tty.write('The plan is valid but has unresolved choices; save it and finish them later.\n')
                tty.write(choices + '\n> ')
                tty.flush()
                answer = tty.readline(64).strip().lower()
                if answer in ('', 'q', 'quit'):
                    tty.write('Nothing was saved or applied.\n')
                    return 0
                if answer in ('e', 'explain'):
                    tty.write((json.dumps(self.validator().explain(plan), indent=2, ensure_ascii=False)
                               if report['valid'] else render(report)) + '\n')
                    continue
                if answer in ('s', 'save') or (answer in ('r', 'review') and ready):
                    meta = self.drafts().save(plan, origin='terminal')
                    tty.write('Saved draft %s. Review it later with: netclaw setup review %s\n' % (meta['ref'], meta['ref']))
                    if answer in ('s', 'save'):
                        return 0
                    session.close()
                    session = None
                    return self.review(meta['ref'])
        finally:
            if session is not None:
                session.close()

    def dispatch(self, argv):
        if not argv:
            return self.interactive()
        head, rest = argv[0], argv[1:]
        if head in ('-h', '--help', 'help'):
            print(__doc__.strip())
            return 0
        if head == '--plan':
            if len(rest) != 1:
                raise Invalid('plan_required')
            return self.apply_file(rest[0])
        if head in PENDING:
            self.note('`netclaw setup %s` is not available yet (spec 315 %s).' % (head, PENDING[head]))
            return 2
        one = lambda: rest[0] if len(rest) == 1 else (_ for _ in ()).throw(Invalid(head + '_argument_required'))
        if head in ('validate', 'explain'):
            return self.validate(one(), explain=head == 'explain')
        if head == 'review':
            return self.review(one())
        if head == 'drafts':
            return self.list_drafts()
        if head == 'resume':
            return self.resume(one())
        if head == 'status':
            if len(rest) > 1:
                raise Invalid('status_argument_invalid')
            return self.status(rest[0] if rest else None)
        if head in ('verify', 'report'):
            return self.engine([head, '--run-id', one()])
        if head == 'cleanup':
            preview = '--preview' in rest
            ids = [a for a in rest if a != '--preview']
            if len(ids) != 1:
                raise Invalid('run_id_required')
            return self.engine(['cleanup-preview' if preview else 'cleanup', '--run-id', ids[0]])
        if head == 'existing':
            return self.existing()
        raise Invalid('unknown_command')


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = '--json' in argv
    argv = [a for a in argv if a != '--json']
    os.umask(0o077)
    out = Output(as_json)
    try:
        return Setup(as_json).dispatch(argv)
    except ReviewRefused as error:
        out({'protocol': 1, 'type': 'error', 'code': error.code})
        return 3
    except Conflict as error:
        out({'protocol': 1, 'type': 'error', 'code': error.code})
        return 7
    except Invalid as error:
        out({'protocol': 1, 'type': 'error', 'code': error.code})
        return 2
    except (OSError, ValueError, KeyError, TypeError):
        out({'protocol': 1, 'type': 'error', 'code': 'setup_operation_failed'})
        return 5


if __name__ == '__main__':
    raise SystemExit(main())
