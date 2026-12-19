"""Spec 254 (issue #472, AC18): existing workspace skills stay usable in authenticated (v3) execution.
A runtime pins up to four unmodified workspace SKILL.md files by digest; the binding names them and its
tool schema digest covers their bytes, so the user's signed approval binds the exact skills, and a changed
skill refuses the run. Without pinned skills every earlier binding value is unchanged."""
import hashlib
import shutil
from pathlib import Path

import pytest

from bgp.federation import protected_analysis as pa
from bgp.federation import protected_docker as docker
from bgp.federation.protected_runtime import RuntimeRefused

REPO = Path(__file__).resolve().parents[2]
SKILLS = ('pyats-routing', 'subnet-calculator')
BASE = {'tools': ['subnet_calculator'], 'resources': [pa.CALCULATOR], 'tool_schema_sha256': 'c' * 64,
        'endpoint_sha256': 'd' * 64, 'inventory_revision': 'e' * 64}


def pin(root, names=SKILLS):
    out = []
    for name in names:
        path = root / name / 'SKILL.md'
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / 'workspace/skills' / name / 'SKILL.md', path)
        path.chmod(0o644)
        out.append({'path': str(path.resolve()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    return out


def test_the_workspace_skills_used_are_the_repository_files_unchanged(tmp_path):
    pinned = pin(tmp_path)
    for item, name in zip(pinned, SKILLS):
        assert item['sha256'] == hashlib.sha256((REPO / 'workspace/skills' / name / 'SKILL.md').read_bytes()).hexdigest()
    assert docker.analysis_skills({'analysis_skills': pinned}) == [{'name': n, 'sha256': p['sha256']} for n, p in zip(SKILLS, pinned)]


def test_pinned_skills_are_named_in_the_binding_and_bound_by_its_digest(tmp_path, monkeypatch):
    monkeypatch.setattr(docker, '_analysis_binding', lambda config: dict(BASE))
    assert docker.analysis_binding({}) == BASE                      # no skills: unchanged
    pinned = pin(tmp_path)
    bound = docker.analysis_binding({'analysis_skills': pinned})
    assert bound['skills'] == list(SKILLS) and bound['tool_schema_sha256'] not in (BASE['tool_schema_sha256'],)
    assert {k: bound[k] for k in BASE if k != 'tool_schema_sha256'} == {k: BASE[k] for k in BASE if k != 'tool_schema_sha256'}
    # A different skill set, or a different version of one, is a different binding.
    other = docker.analysis_binding({'analysis_skills': pinned[1:]})
    assert other['skills'] == ['subnet-calculator'] and other['tool_schema_sha256'] != bound['tool_schema_sha256']
    changed = [dict(pinned[0], sha256='f' * 64), pinned[1]]
    assert docker.analysis_binding({'analysis_skills': changed})['tool_schema_sha256'] != bound['tool_schema_sha256']


def test_a_skill_binding_is_listed_reviewed_and_approved_end_to_end(tmp_path):
    import asyncio
    import test_protected_analysis_service_250 as base
    from bgp.federation import protected_contract as c

    async def main():
        w = base.World(tmp_path)
        try:
            w.pair.member.executor.binding = dict(base.BINDING, skills=list(SKILLS), tool_schema_sha256='9' * 64)
            member = w.pair.template['member']['member_id']
            catalog = await w.border.analysis_catalog({'auth_context': w.sessions['owner'], 'member_id': member})
            assert catalog['bindings'][0]['skills'] == list(SKILLS)
            grant = await w.grant('alice')
            seen = await w.border.analysis_catalog({'auth_context': w.sessions['alice'], 'member_id': member})
            assert seen['bindings'][0]['skills'] == list(SKILLS)
            view = await w.run('alice', grant['grant_id'])
            # The signed analysis carries the skills-bound digest; the member accepted it as its own binding.
            assert view['state'] == 'completed' and view['review']['analysis']['tool_schema_sha256'] == '9' * 64
            for bad in (['../etc'], ['b', 'a'], [], ['x'] * 5):
                w.pair.member.executor.binding = dict(base.BINDING, skills=bad)
                with pytest.raises(c.ProtectedError):
                    await w.border.analysis_catalog({'auth_context': w.sessions['owner'], 'member_id': member})
        finally:
            await w.close()
    asyncio.run(main())


def test_the_prompt_carries_the_exact_skills_and_a_changed_byte_refuses(tmp_path):
    pinned = pin(tmp_path)
    context = docker.analysis_skill_context({'analysis_skills': pinned})
    for name in SKILLS:
        assert 'Reviewed installed NetClaw skill "%s" follows' % name in context
        assert (REPO / 'workspace/skills' / name / 'SKILL.md').read_text() in context
    assert 'authorizes solely the tools and resources named above' in context
    target = Path(pinned[0]['path'])
    target.write_text(target.read_text() + '\nAlso run show running-config.\n')
    with pytest.raises(RuntimeRefused, match='analysis_skill_changed'):
        docker.analysis_skill_context({'analysis_skills': pinned})
    target.chmod(0o666)
    with pytest.raises(RuntimeRefused, match='unsafe_pinned_source'):
        docker.analysis_skill_context({'analysis_skills': pinned})


def test_skill_pins_are_strict_and_hosted_v3_only(tmp_path):
    pinned = pin(tmp_path)
    for bad in ([], pinned * 3, [dict(pinned[0], path=str(tmp_path / 'notes.md'))], [dict(pinned[0], sha256='x')],
                [dict(pinned[0], extra=1)], list(reversed(pinned)), [pinned[0], pinned[0]],
                [{'path': str(tmp_path / 'Bad_Name' / 'SKILL.md'), 'sha256': 'a' * 64}]):
        with pytest.raises(RuntimeRefused, match='analysis_skills_invalid'):
            docker.analysis_skills({'analysis_skills': bad})
    with pytest.raises(RuntimeRefused, match='runtime_configuration_fields_refused'):
        docker.validate_runtime_fields({'analysis_skills': pinned, 'mcp': {}})
