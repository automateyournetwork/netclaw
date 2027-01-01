# Tasks: EVE-NG Pro support and a read-only mode

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md)

- [X] T001 [US1] Use the reported console port in `eve_client.py` and `tools_node.py`; limit the formula to Community
- [X] T002 [US2] Drop wire-encoding headers from cached responses in `eve_client.py`
- [X] T003 [US2] List each lab once by its real path in `eve_client.py`
- [X] T004 [US2] Read Professional config sets and keep config text out of summaries in `tools_config.py`
- [X] T005 [US1] [US2] Add `tests/test_eve_pro_reads.py`, and give the formula test in `tests/test_211_eve_hardening.py` a Community version
- [X] T006 [US3] Annotate all 39 tools
- [X] T007 [US3] Add `EVE_READ_ONLY` to the tool list and the API client
- [X] T008 [US3] Check lab and folder paths, and remove password fields from node details
- [X] T009 [US3] Add `tests/test_eve_read_only.py`
- [X] T010 Make `tests/test_eve_skills_smoke.py` recognize tools registered through `_task_tool`
- [X] T011 Update `README.md` and `.env.example`
- [X] T012 Record results in [verification.md](verification.md)
- [ ] T013 Version, changelog and release notes, once the maintainer picks the number
