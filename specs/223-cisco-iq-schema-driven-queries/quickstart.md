# Quickstart: Spec 223

```bash
tests/cisco-iq/run-tests.sh                     # offline, stdlib only
scripts/integrations/cisco-iq-enable.sh explain-coverage --file saved-asset.json --as-of 2026-12-15
```

Regenerate the route matrix after Cisco publishes new specs (maintenance; needs PyYAML):

```bash
python3 tests/cisco-iq/extract_read_routes.py "$DIR" <fetch-date>
python3 tests/cisco-iq/render_read_routes.py > workspace/skills/cisco-iq/references/api-coverage.md
```
