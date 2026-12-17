# Plan
Python 3.10+, stdlib only. Edits to four reviewed upstream files (`tools/factory.py`, `config/settings.py`, `api/client.py`, `config/urls.json`) are generated as single-span, sha256-pinned edits in the existing `ise` component of `config/fastmcp-external-patches.json`, applied by `scripts/apply-fastmcp-patches.py`. Tests: `tests/fastmcp/test_ise_spec235.py`.
