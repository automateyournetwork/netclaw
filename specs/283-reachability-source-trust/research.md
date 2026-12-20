# Findings and constraints

SSH previously chose automatic host-key acceptance when the optional host-key setting was missing. REST collection used the process trust store or disabled verification. MCP copied settings into process-wide credential names. A targeted inventory could redirect a testbed login, and endpoint changes could reuse the previous cache. Each must fail closed or be isolated before collection.
