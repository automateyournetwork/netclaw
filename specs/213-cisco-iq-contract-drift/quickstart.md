# Quickstart (spec 213)

```bash
# Unattended agent: create a service-account-owned key with exactly the role the agent needs
# (it receives discover, describe, query; never mutate). Then:
printf '%s' "$CISCO_IQ_KEY" | scripts/integrations/cisco-iq-enable.sh enable --region us --key-stdin
# Optional: global host with X-IQ-Region instead of the regional host
printf '%s' "$CISCO_IQ_KEY" | scripts/integrations/cisco-iq-enable.sh enable --region emea --host global --key-stdin

# Existing 2.0.0 installs: re-apply the registration (adds transport: streamable-http)
scripts/integrations/cisco-iq-enable.sh update

scripts/integrations/cisco-iq-enable.sh policy-check --documented   # allowed: discover, describe, query; denied: mutate
scripts/integrations/cisco-iq-enable.sh diagnose                    # offline
scripts/integrations/cisco-iq-enable.sh diagnose --live --json      # opt-in, needs a real key
```

Validate offline: `bash tests/cisco-iq/run-tests.sh`.
