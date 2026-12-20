# Research

- **HSRP:** the active router has the highest priority, defaulting to 100; ties go to the highest interface IP. Preemption decides whether a higher-priority router takes over again. **VRRP:** the master has the highest priority, and preemption is on by default. Inferring the active router from configuration is therefore correct only after the group has converged with preemption, so the result marks it as inferred and asks for the operational state.
- `show standby brief` and `show vrrp brief` print abbreviated interface names (`Gi1`). They are mapped to the configured names.
- **BIG-IP:** `GET /mgmt/tm/cm/failover-status` gives status ACTIVE, STANDBY, OFFLINE or FORCED OFFLINE. A standby unit does not process traffic for floating traffic-group addresses.
- **Tokens:** about 4 characters per token is a conservative estimate for JSON. Removing whole list items keeps the result valid and auditable.
- **Retries:** paramiko signals authentication failures with `AuthenticationException`, which subclasses `SSHException`, so they are excluded by name. `urllib` wraps socket errors in `URLError`.
