# Quickstart: Spec 226

```bash
tests/cisco-iq/run-tests.sh
python3 tests/cisco-iq/extract_openapi_fields.py "$DIR" "$(date -u +%F)"   # maintenance, needs PyYAML
scripts/integrations/cisco-iq-enable.sh diagnose --live --json
```
