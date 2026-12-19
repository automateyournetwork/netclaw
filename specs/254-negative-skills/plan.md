# Plan

1. `protected_docker.py`: `analysis_skills`, `analysis_skill_context`, `analysis_binding` wrapper, runtime field acceptance (hosted only), prompt and per-run check.
2. `protected_analysis_service.py`: catalog `skills` field; a delegation's share must fit the parent's remainder.
3. `protected_analysis.py`: `SKILL_NAME`.
4. Tests: `test_protected_negative_254.py` (AC16 sweep), `test_protected_skills_254.py` (AC18); 253 pool test adjusted to the stricter share rule.
5. HUD: skills in the binding list.
6. Live (`qualify_service.py --scenario skills|skill_changed|inject`); docs; release 2.1.31.

## Tasks
- [x] AC16 sweep: prompts, UI bypass, annotations, Code Mode, sub-agents and members
- [x] AC18 pinned workspace skills, binding, prompt, per-run check
- [x] HUD
- [x] Tests
- [x] Live: skills; changed skill; injected task
