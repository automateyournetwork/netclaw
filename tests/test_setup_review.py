"""Spec 315: the terminal apply review a person reads, and which checkouts it accepts."""
import copy
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / 'scripts/lib')); sys.path.insert(0, str(ROOT / 'tests'))
from test_setup_plan import sample_plan
from setup_engine import ReviewAuthority, ReviewRefused
from setup_observation import canonical_origin, source_identity
from setup_plan import PlanValidator
from setup_state import Conflict
import setup_transport
from setup_review import summary


class OriginTests(unittest.TestCase):
    def test_https_and_ssh_forms_of_the_netclaw_repository_are_accepted(self):
        for url in ['https://github.com/automateyournetwork/netclaw.git',
                    'https://github.com/automateyournetwork/netclaw',
                    'git@github.com:automateyournetwork/netclaw.git',
                    'git@github.com:automateyournetwork/netclaw',
                    'ssh://git@github.com/automateyournetwork/netclaw.git']:
            self.assertTrue(canonical_origin(url), url)

    def test_forks_lookalikes_other_hosts_and_embedded_credentials_are_refused(self):
        for url in ['https://github.com/someone/netclaw.git',
                    'git@github.com:automateyournetwork/netclaw-tools.git',
                    'git@gitlab.com:automateyournetwork/netclaw.git',
                    'https://token@github.com/automateyournetwork/netclaw.git',
                    'ssh://git@github.com:2222/automateyournetwork/netclaw.git',
                    '/srv/mirror/netclaw.git', '']:
            self.assertFalse(canonical_origin(url), url)

    def repository(self, temp, origin):
        repo = Path(temp).resolve() / 'checkout'; repo.mkdir(mode=0o700)
        env = {**os.environ, 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1',
               'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
               'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.invalid'}
        (repo / 'README.md').write_text('fixture\n')
        (repo / 'config').mkdir(mode=0o700)
        (repo / 'config/setup-engine.json').write_bytes((ROOT / 'config/setup-engine.json').read_bytes())
        for args in (['init', '-q'], ['add', 'README.md', 'config'], ['commit', '-qm', 'fixture'], ['remote', 'add', 'origin', origin]):
            subprocess.run(['/usr/bin/git', '-C', str(repo), *args], check=True, env=env)
        return repo

    def test_an_ssh_clone_is_observed_like_an_https_clone(self):
        with tempfile.TemporaryDirectory() as temp:
            identity = source_identity(self.repository(temp, 'git@github.com:automateyournetwork/netclaw.git'))
            self.assertEqual(len(identity['commit']), 40); self.assertFalse(identity['dirty'])

    def test_a_fork_checkout_is_still_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(Conflict) as caught:
                source_identity(self.repository(temp, 'git@github.com:someone/netclaw.git'))
            self.assertEqual(str(caught.exception), 'source_origin_mismatch')

    def test_the_refusal_says_what_origin_is_expected(self):
        text = load_setup().render({'type': 'error', 'code': 'source_origin_mismatch'})
        self.assertIn('Refused: source_origin_mismatch', text)
        self.assertIn('github.com/automateyournetwork/netclaw', text)

    def test_unsafe_parent_names_the_shared_folder_and_the_fix(self):
        module = load_setup()
        with tempfile.TemporaryDirectory() as temp:
            shared = Path(temp).resolve() / 'shared'; shared.mkdir(); shared.chmod(0o775)
            checkout = shared / 'netclaw'; checkout.mkdir(mode=0o755)
            self.assertEqual(module.unsafe_ancestors(checkout), [shared])
            text = module.render({'type': 'error', 'code': 'unsafe_parent'}, checkout)
            self.assertIn(str(shared), text); self.assertIn('chmod g-w,o-w', text)
            shared.chmod(0o755)
            self.assertEqual(module.unsafe_ancestors(checkout), [])


def load_setup():
    spec = importlib.util.spec_from_file_location('netclaw_setup', ROOT / 'scripts/netclaw-setup.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


class FakeTTY:
    def __init__(self, answers):
        self.answers = list(answers); self.written = []

    def write(self, text): self.written.append(text)

    def flush(self): pass

    def readline(self, limit): return self.answers.pop(0) + '\n'

    @property
    def text(self): return ''.join(self.written)


class FakeEngine:
    def __init__(self):
        self.validator = PlanValidator(ROOT)

    def review_binding(self, plan):
        return {'planHash': self.validator.explain(plan)['hash']}


def demo_plan():
    plan = sample_plan('/private/tmp/netclaw-review')
    claw = plan['claws'][0]
    claw['capabilities']['components'] = ['subnet-calc', 'netbox']
    claw['settings']['NETBOX_TOKEN'] = {'kind': 'secret', 'key': 'NETBOX_TOKEN', 'owner': claw['id'], 'source': 'prompt'}
    return plan


class ReviewTests(unittest.TestCase):
    def session(self, answers):
        session = object.__new__(setup_transport.TerminalSession)
        session.tty = FakeTTY(answers); session.authority = ReviewAuthority('test'); session.tools_text = None
        return session

    def expected(self, plan):
        return 'APPLY ' + PlanValidator(ROOT).explain(plan)['hash'][:12]

    def test_review_is_a_short_readable_summary_not_the_plan_json(self):
        plan = demo_plan(); session = self.session([self.expected(plan)])
        session.review(FakeEngine(), plan)
        text = session.tty.text
        self.assertLess(text.count('\n'), 45, text)
        self.assertNotIn('"claws"', text); self.assertNotIn('"effects"', text)
        for fact in ['Fixture', '/private/tmp/netclaw-review/claw', 'OpenClaw', 'anthropic', 'fixture-model',
                     'subnet-calc', 'netbox', '18791', 'ANTHROPIC_API_KEY', 'NETBOX_TOKEN', 'NETBOX_URL',
                     'testing', self.expected(plan)]:
            self.assertIn(fact, text)

    def test_details_shows_the_exact_plan_and_asks_again(self):
        plan = demo_plan(); session = self.session(['details', self.expected(plan)])
        approval = session.review(FakeEngine(), plan)
        self.assertIsNotNone(approval)
        text = session.tty.text
        self.assertIn('"claws"', text); self.assertIn('"effects"', text)
        self.assertEqual(text.count('to proceed'), 2)

    def test_anything_else_cancels(self):
        plan = demo_plan()
        for answer in ['', 'no', 'APPLY 000000000000', 'apply']:
            with self.assertRaises(ReviewRefused):
                self.session([answer]).review(FakeEngine(), plan)

    def test_phases_that_write_nothing_are_not_claimed(self):
        plan = demo_plan()
        effects = [{'phase': p, 'component': None, 'id': 'fixture-claw:' + p} for p in ('home', 'inventory', 'identity', 'services')]
        text = '\n'.join(summary(plan, {'effects': effects, 'configurationRequired': []}))
        self.assertIn('create the new home folder', text)
        self.assertNotIn('identity files', text); self.assertNotIn('inventory', text.split('This run will:')[1])
        plan['identity'] = [{'owner': 'fixture-claw', 'kind': 'soul', 'path': '/x/SOUL.md', 'sha256': 'a' * 64}]
        plan['inventory'] = [{'owner': 'fixture-claw', 'kind': 'testbed-yaml', 'path': '/x/testbed.yaml', 'sha256': 'b' * 64}]
        text = '\n'.join(summary(plan, {'effects': effects, 'configurationRequired': []}))
        self.assertIn('/x/SOUL.md', text); self.assertIn('/x/testbed.yaml', text)
        plan['identity'] = []; plan['inventory'] = []; plan['claws'][0]['testbed'] = {'mode': 'dynamic', 'sources': ['netbox']}
        text = '\n'.join(summary(plan, {'effects': effects, 'configurationRequired': []}))
        self.assertIn('dynamic testbed policy', text)

    def test_risk_plans_list_every_claw(self):
        plan = demo_plan(); border = plan['claws'][0]; border['role'] = 'border'
        member = copy.deepcopy(border); member.update(id='member', role='member', displayName='Member one', runtimeHome='/private/tmp/other')
        member['endpoints'] = {**member['endpoints'], 'gatewayPort': 18801}
        plan.update(shape='risk', claws=[border, member])
        text = '\n'.join(summary(plan, {'effects': [], 'configurationRequired': []}))
        for fact in ['Fixture', 'Member one', '/private/tmp/other', '18801', 'border', 'member']:
            self.assertIn(fact, text)


if __name__ == '__main__':
    unittest.main()
