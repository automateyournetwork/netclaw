# Isolated subject workers

The Border serves the named user. Its workspace backend accepts only the principal from the current protected session. A worker is provisioned for exactly one authority, immutable subject, runtime and approved location. Provisioning a second location for that subject creates another worker with a separate certificate, ledger and sandbox. The Border chooses a healthy eligible location before it reserves a new attempt, stores the chosen certificate fingerprint, then sends the request. Every status, cancel and reconciliation call uses that original fingerprint. A lost response never moves an existing attempt to another worker.

## Provisioning

1. On each worker host, allocate a private service account, a 0700 state directory and a separate 0600 canary file containing a random non-secret marker. The OS account owns the worker configuration and private files. Keep the runtime binaries and dependencies in administrator-managed code-only directories. Supply the complete dependency roots for the chosen harness. Shared immutable binaries and agent instructions can be reused. Credentials, data directories, source checkouts with private configurations, user homes and sibling workspaces cannot be dependency roots.
2. Give the worker a unique TLS certificate/key and its trusted client CA. Record the SHA-256 fingerprints of the eligible Border client certificates. At each eligible Border install a 0600 private configuration with the verifiable HTTPS origin, exact leaf certificate fingerprint, CA and client key pair. Each configured worker location must be in the storage cohort's approved locations. An additional named account needs its own provisioned worker binding before it can execute. Human requests never carry these addresses, keys or settings.
3. Install the worker and runtime code on the host. Run the following as the worker service account under the service manager. Keep its claim database and worker certificate across service restarts.

```sh
python3 scripts/workspace-runtime/worker.py --config /srv/netclaw-worker/config.json
```

The worker configuration uses these fields. File paths must be absolute. Private credential/configuration files need mode 0600 and the owning service UID. The Border validates its own private configuration and material independently.

| Worker fields | Values |
| --- | --- |
| Identity | `schema: 1`, `authority`, `subject`, `kind` (OpenClaw uses `openclaw`, Hermes uses `hermes`), `location`. Use the exact namespace and immutable R15a subject returned by the trusted authority. |
| Ingress | `listen`, `port`, `certFile`, `keyFile`, `caFile`, `clientFingerprints` (lowercase 64-digit SHA-256 DER fingerprints). Restrict ingress to the eligible Borders. |
| Runtime | `stateDir`, `privateCanary`, `runtimeReadRoots`, `python`, `model`, `providerUrl`. The latter names one fixed compatible chat-completions path. A remote provider uses HTTPS. A loopback-only HTTP provider is also supported. Optional `providerCA` and `providerKeyFile` stay in the supervisor. |
| Provider deadline | The optional integer `providerTimeoutSeconds` accepts 1–180 seconds and defaults to 90 seconds. A slower local CPU model can receive a longer deadline within this ceiling. An expired sent request retains its unknown outcome. |
| OpenClaw | `node` and `openclaw` point to the qualified Node executable and installed OpenClaw CLI module. The worker launches a new local agent turn with tool denial, elevated actions disabled and its own restricted state and session ID. |
| Hermes | `python` points to the qualified interpreter/environment and `hermesSource` to the pinned v0.21.6 source tree. The worker starts the native agent with an empty tool set, memory/context discovery disabled and a bounded input history. |
| Optional device diagnostics | `diagnostics: {address,port,user,hostKey,identityFile}`. Provide one literal IP, one read-only device login, a pinned Ed25519 or ECDSA-P256 public server key, and a dedicated 0600 SSH identity for this subject. The endpoint must independently restrict that account to read-only diagnostics. The model never receives the address or SSH key. |

The Border runtime descriptor has `schema: 1`, the matching `installationId`, the authority namespace, and a `bindings` array. Each binding has `subject`, `kind`, `location`, `url` (exact HTTPS origin), `caFile`, `certFile`, `keyFile` and `serverFingerprint`. The same subject can have one binding per approved location. A running group may bind several Border client fingerprints to one worker. Rotate certificates after reconciling original attempts and preserving their worker ledger. A missing original binding makes its outcome unavailable.

## Filesystem and provider boundaries

On macOS, the worker starts each native subject process under a default-deny Seatbelt profile. On Linux it uses bubblewrap with separate namespaces, a local network namespace, all capabilities dropped and nested user namespaces disabled. A fresh native process must prove the host canary is unreadable before readiness succeeds. The worker checks the selected executable and source identities and the canary before a new turn. The writable attempt directory holds only the inputs derived from the selected subject. Its provider relay is restricted to one approved completion with the selected model, bounded output and zero tools. Reaching the actual provider irreversibly consumes the attempt. Memory, tickets, RAG/SSH credentials and control-plane access from the user's ordinary installation stay outside the sandbox.

Linux needs permission to create the worker's user/network namespaces. On Ubuntu 24.04 a stock install can deny bubblewrap setup. The Linux witness used a root-owned, service-group-only executable at `/usr/libexec/netclaw-workspace/bwrap` with an administrator-provisioned application-specific AppArmor user-namespace profile. The global unprivileged-user-namespace policy stayed enabled. The worker accepts this location or the root-owned distro `/usr/bin/bwrap`. Failure to establish namespaces leaves the worker unavailable. [Ubuntu AppArmor guidance](https://documentation.ubuntu.com/security/security-features/privilege-restriction/apparmor/)

## Dispatch, status and terminal input

The internal mTLS POST endpoint accepts a typed operation, bound authority/subject/location, immutable resource ID and original nonce. Both sides check the authenticated peer certificate. The worker stores a digest of the normalized admission and a single claim before starting a native turn. A matching repeat resolves its existing outcome. A competing payload fails. Restart converts a previously running attempt to unknown, and a cancelled sent call also retains uncertainty. The worker permits two simultaneous attempts per subject. The cohort's durable quota rules also apply.

Messages and jobs carry up to 16 KiB of input and up to 24 server-selected history messages within 64 KiB. Attachments for the private terminal are limited to 16 subject-owned named text files and 32 KiB total. Local terminal inputs accept `pwd`, `ls` and `cat <one attached filename>`. An optional configured SSH endpoint also accepts exactly `show version` and `show interfaces status`. Each input uses one bounded SSH exec channel with strict host-key pinning and fresh public-key authentication. The client resumes the terminal's owned input/output record. This qualification uses real SSH against an isolated synthetic network device. Interactive SSH shells, production devices and writes retain their existing control paths. Subsequent terminal inputs have their own nonces and remain attached to the owning terminal in the cohort.

Use the original ID and nonce to poll or cancel from the same principal. Ready state is a successful fresh mTLS handshake to the specific workload. A refusal, unhealthy runtime, stale identity, unmatched result or oversized reply denies delivery. Client credentials, control-plane keys, allowed network targets and the supervisor's provider credential never appear in the public workspace API.
