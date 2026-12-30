# NetClaw CLI and interface reference

Repository script entry points, non-vendored Python/shell launchers, npm scripts and Node service/preview launchers. Static declarations include positional args, defaults and choices when present; delegated upstream/runtime CLIs require their installed help. MCP source signatures are not runtime schema attestations.

Generated with `python3 scripts/build-hud-reference.py`. Nothing is executed during extraction.

## Modalities

Canvas branching chat; HUD dashboards; terminal/TUI; Slack and WebEx; mobile text, voice, QR/deep links and camera/microphone capture; MCP stdio/HTTP; external eN2N and internal iN2N delegation. Availability depends on installed/configured integrations. Mobile has no local LLM runtime; Border or a delegated member answers.

## Top-level command

Run `scripts/netclaw` for the interactive menu. `tui` delegates to OpenClaw (`openclaw tui`) or Hermes (`hermes --tui`). `install` forwards arguments to scripts/install.sh. `help`, `-h`, `--help` display the built-in summary.

`peering`: status (default), bgp, n2n, ngrok, up, down, announce.

`risk`: status (default), members, health, add <profile|custom> <name> [csv-skills], remove <member>, role <role> <risk-name> [stacks], edge-check (aliases edge_check/preflight), token [--edge] [label], enroll-mobile [label] (alias enroll_mobile), route <request> [capability].

`chats`: list, <id-prefix> to tail, --watch (alias watch) [seconds]. `link` recreates the local launcher symlink. These commands may mutate state; documentation is not authorization to run them.

## HTTP and MCP

[HUD OpenAPI JSON](hud-openapi.json) inventories every registered HUD HTTP route. Generic schemas remain unspecified; detailed schemas exist for RAG retrieval/upload. [Machine-readable reference](interfaces.json) includes source-declared MCP signatures and daemon route conditions. MCP is JSON-RPC, not REST; use tools/list from the installed server for authoritative schemas. This reference does not contact servers, execute tools or include configuration values.

## .specify/extensions/git/scripts/bash/auto-commit.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cached`, `--exclude-standard`, `--is-inside-work-tree`, `--name-only`, `--others`, `--quiet`

```text
L6: # Usage: auto-commit.sh <event_name>
L13: echo "Usage: $0 <event_name>" >&2
L40: if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
L121: if git diff --quiet HEAD 2>/dev/null && git diff --cached --quiet 2>/dev/null && [ -z "$(git ls-files --others --exclude-standard 2>/dev/null)" ]; then
L138: _secret_paths=$( { git ls-files --others --exclude-standard; git diff --name-only HEAD 2>/dev/null; git diff --cached --name-only; } \
```

## .specify/extensions/git/scripts/bash/create-new-feature.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--abbrev-ref`, `--all`, `--allow-existing-branch`, `--arg`, `--dry-run`, `--heads`, `--help`, `--is-inside-work-tree`, `--json`, `--list`, `--number`, `--prune`, `--short-name`, `--show-toplevel`, `--timestamp`

```text
L19: case "$arg" in
L20: --json)
L23: --dry-run)
L26: --allow-existing-branch)
L29: --short-name)
L31: echo 'Error: --short-name requires a value' >&2
L37: echo 'Error: --short-name requires a value' >&2
L42: --number)
L44: echo 'Error: --number requires a value' >&2
L50: echo 'Error: --number requires a value' >&2
L55: echo 'Error: --number must be a non-negative integer' >&2
L59: --timestamp)
L62: --help|-h)
L63: echo "Usage: $0 [--json] [--dry-run] [--allow-existing-branch] [--short-name <name>] [--number N] [--timestamp] <feature_description>"
L66: echo "  --json              Output in JSON format"
L67: echo "  --dry-run           Compute branch name without creating the branch"
L68: echo "  --allow-existing-branch  Switch to branch if it already exists instead of failing"
L69: echo "  --short-name <name> Provide a custom short name (2-4 words) for the branch"
L70: echo "  --number N          Specify branch number manually (overrides auto-detection)"
L71: echo "  --timestamp         Use timestamp prefix (YYYYMMDD-HHMMSS) instead of sequential numbering"
L72: echo "  --help, -h          Show this help message"
L78: echo "  $0 'Add user authentication system' --short-name 'user-auth'"
L79: echo "  $0 'Implement OAuth2 integration for API' --number 5"
L80: echo "  $0 --timestamp --short-name 'user-auth' 'Add user authentication'"
L84: *)
L93: echo "Usage: $0 [--json] [--dry-run] [--allow-existing-branch] [--short-name <name>] [--number N] [--timestamp] <feature_description>" >&2
L154: remote_highest=$(GIT_TERMINAL_PROMPT=0 git ls-remote --heads "$remote" 2>/dev/null | sed 's|.*refs/heads/||' | _extract_highest_number)
L175: git fetch --all --prune >/dev/null 2>&1 || true
L195: # ---------------------------------------------------------------------------
L202: # ---------------------------------------------------------------------------
L240: elif git rev-parse --show-toplevel >/dev/null 2>&1; then
L241: REPO_ROOT=$(git rev-parse --show-toplevel)
L256: elif git -C "$REPO_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
L328: # Warn if --number and --timestamp are both specified
L330: >&2 echo "[specify] Warning: --number is ignored when --timestamp is used"
L384: current_branch="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
L385: if git branch --list "$BRANCH_NAME" | grep -q .; then
L397: >&2 echo "Error: Branch '$BRANCH_NAME' already exists. Rerun to get a new timestamp or use a different --short-name."
L400: >&2 echo "Error: Branch '$BRANCH_NAME' already exists. Please use a different feature name or specify a different number with --number."
L424: --arg branch_name "$BRANCH_NAME" \
L425: --arg feature_num "$FEATURE_NUM" \
L429: --arg branch_name "$BRANCH_NAME" \
L430: --arg feature_num "$FEATURE_NUM" \
```

## .specify/extensions/git/scripts/bash/git-common.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--is-inside-work-tree`

```text
L11: git -C "$repo_root" rev-parse --is-inside-work-tree >/dev/null 2>&1
```

## .specify/extensions/git/scripts/bash/initialize-repo.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow-empty`, `--is-inside-work-tree`

```text
L44: if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
L52: _git_out=$(git commit --allow-empty -q -m "$COMMIT_MSG" 2>&1) || { echo "[specify] Error: git commit failed: $_git_out" >&2; exit 1; }
```

## .specify/integrations/codex/scripts/update-context.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--show-toplevel`

```text
L15: git_root="$(git rev-parse --show-toplevel 2>/dev/null || true)"
```

## .specify/scripts/bash/check-prerequisites.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--arg`, `--argjson`, `--help`, `--include-tasks`, `--json`, `--paths-only`, `--require-tasks`

```text
L8: # Usage: ./check-prerequisites.sh [OPTIONS]
L11: #   --json              Output in JSON format
L12: #   --require-tasks     Require tasks.md to exist (for implementation phase)
L13: #   --include-tasks     Include tasks.md in AVAILABLE_DOCS list
L14: #   --paths-only        Only output path variables (no validation)
L15: #   --help, -h          Show help message
L31: case "$arg" in
L32: --json)
L35: --require-tasks)
L38: --include-tasks)
L41: --paths-only)
L44: --help|-h)
L46: Usage: check-prerequisites.sh [OPTIONS]
L51: --json              Output in JSON format
L52: --require-tasks     Require tasks.md to exist (for implementation phase)
L53: --include-tasks     Include tasks.md in AVAILABLE_DOCS list
L54: --paths-only        Only output path variables (no prerequisite validation)
L55: --help, -h          Show this help message
L59: ./check-prerequisites.sh --json
L62: ./check-prerequisites.sh --json --require-tasks --include-tasks
L65: ./check-prerequisites.sh --paths-only
L70: *)
L71: echo "ERROR: Unknown option '$arg'. Use --help for usage information." >&2
L93: --arg repo_root "$REPO_ROOT" \
L94: --arg branch "$CURRENT_BRANCH" \
L95: --arg feature_dir "$FEATURE_DIR" \
L96: --arg feature_spec "$FEATURE_SPEC" \
L97: --arg impl_plan "$IMPL_PLAN" \
L98: --arg tasks "$TASKS" \
L164: --arg feature_dir "$FEATURE_DIR" \
L165: --argjson docs "$json_docs" \
```

## .specify/scripts/bash/common.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--abbrev-ref`, `--is-inside-work-tree`, `--show-toplevel`

```text
L9: # Use -- to handle paths starting with - (e.g., -P, -L)
L38: if git rev-parse --show-toplevel >/dev/null 2>&1; then
L39: git rev-parse --show-toplevel
L59: git -C "$repo_root" rev-parse --abbrev-ref HEAD
L114: git -C "$repo_root" rev-parse --is-inside-work-tree >/dev/null 2>&1
L319: case "$(basename "$ext")" in .*) continue;; esac
```

## .specify/scripts/bash/create-new-feature.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--arg`, `--help`, `--json`, `--list`, `--number`, `--prune`, `--short-name`, `--timestamp`

```text
L13: case "$arg" in
L14: --json)
L17: --short-name)
L19: echo 'Error: --short-name requires a value' >&2
L24: # Check if the next argument is another option (starts with --)
L26: echo 'Error: --short-name requires a value' >&2
L31: --number)
L33: echo 'Error: --number requires a value' >&2
L39: echo 'Error: --number requires a value' >&2
L44: --timestamp)
L47: --help|-h)
L48: echo "Usage: $0 [--json] [--short-name <name>] [--number N] [--timestamp] <feature_description>"
L51: echo "  --json              Output in JSON format"
L52: echo "  --short-name <name> Provide a custom short name (2-4 words) for the branch"
L53: echo "  --number N          Specify branch number manually (overrides auto-detection)"
L54: echo "  --timestamp         Use timestamp prefix (YYYYMMDD-HHMMSS) instead of sequential numbering"
L55: echo "  --help, -h          Show this help message"
L58: echo "  $0 'Add user authentication system' --short-name 'user-auth'"
L59: echo "  $0 'Implement OAuth2 integration for API' --number 5"
L60: echo "  $0 --timestamp --short-name 'user-auth' 'Add user authentication'"
L63: *)
L72: echo "Usage: $0 [--json] [--short-name <name>] [--number N] [--timestamp] <feature_description>" >&2
L137: git fetch --all --prune >/dev/null 2>&1 || true
L186: # Convert to lowercase and split into words
L189: # Filter words: remove stop words and words shorter than 3 chars (unless they're uppercase acronyms in original)
L236: # Warn if --number and --timestamp are both specified
L238: >&2 echo "[specify] Warning: --number is ignored when --timestamp is used"
L289: if git branch --list "$BRANCH_NAME" | grep -q .; then
L291: >&2 echo "Error: Branch '$BRANCH_NAME' already exists. Rerun to get a new timestamp or use a different --short-name."
L293: >&2 echo "Error: Branch '$BRANCH_NAME' already exists. Please use a different feature name or specify a different number with --number."
L323: --arg branch_name "$BRANCH_NAME" \
L324: --arg spec_file "$SPEC_FILE" \
L325: --arg feature_num "$FEATURE_NUM" \
```

## .specify/scripts/bash/setup-plan.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--arg`, `--help`, `--json`

```text
L10: case "$arg" in
L11: --json)
L14: --help|-h)
L15: echo "Usage: $0 [--json]"
L16: echo "  --json    Output results in JSON format"
L17: echo "  --help    Show this help message"
L20: *)
L56: --arg feature_spec "$FEATURE_SPEC" \
L57: --arg impl_plan "$IMPL_PLAN" \
L58: --arg specs_dir "$FEATURE_DIR" \
L59: --arg branch "$CURRENT_BRANCH" \
L60: --arg has_git "$HAS_GIT" \
```

## .specify/scripts/bash/update-agent-context.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L37: # Usage: ./update-agent-context.sh [agent_type]
L262: case "$lang" in
L272: *)
L374: printf '%s\n' "---" "description: Project Development Guidelines" "globs: [\"**/*\"]" "alwaysApply: true" "---" "" > "$frontmatter_file"
L518: if ! head -1 "$temp_file" | grep -q '^---'; then
L521: printf '%s\n' "---" "description: Project Development Guidelines" "globs: [\"**/*\"]" "alwaysApply: true" "---" "" > "$frontmatter_file"
L617: case "$agent_type" in
L618: claude)
L621: gemini)
L624: copilot)
L627: cursor-agent)
L630: qwen)
L633: opencode)
L636: codex)
L639: windsurf)
L642: junie)
L645: kilocode)
L648: auggie)
L651: roo)
L654: codebuddy)
L657: qodercli)
L660: amp)
L663: shai)
L666: tabnine)
L669: kiro-cli)
L672: agy)
L675: bob)
L678: vibe)
L681: kimi)
L684: trae)
L687: pi)
L690: iflow)
L693: generic)
L696: *)
L786: log_info "Usage: $0 [claude|gemini|copilot|cursor-agent|qwen|opencode|codex|windsurf|junie|kilocode|auggie|roo|codebuddy|amp|shai|tabnine|kiro-cli|agy|bob|vibe|qodercli|kimi|trae|pi|iflow|generic]"
```

## benchmarks/audit124/gcf_cost.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--iterations`

```text
L14: argparse.ArgumentParser()
L14: p.add_argument('--iterations',type=int,default=20)
```

## benchmarks/gcf_graph_benchmark.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L10: Usage:
```

## benchmarks/gcf_vs_toon_benchmark.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L6: Usage:
```

## blender_addon.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--background`, `--disable-autoexec`, `--factory-startup`, `--netclaw-render`, `--python`, `--python-exit-code`, `--threads`

```text
L398: if __name__ == "__main__" and sys.argv[-2:] == ["--", "--netclaw-render"]:
```

## captures/analysis-20260714/build_report2.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## extensions/netclaw-vscode/package.json

All package.json script commands. Arguments after -- are delegated to the underlying command.

Flags mentioned: `--noEmit`, `--test`

```text
L1: npm run check → tsc --noEmit
L1: npm run build → node build.mjs
L1: npm run test → node --test test/*.test.mjs
L1: npm run test:editor → node scripts/editor.mjs
L1: npm run vscode:prepublish → npm run check && npm run build
L1: npm run package → node scripts/package.mjs
L1: npm run publisher:login → vsce login NetClaw
L1: npm run publisher:verify → vsce verify-pat NetClaw
L1: npm run preview:local → npm run build && node scripts/preview.mjs
L1: npm run preview:workspace → node scripts/workspace-preview.mjs
L1: npm run test:workspace → node --test test/claw-*.test.mjs
```

## extensions/netclaw-vscode/resources/mac-prerequisites.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--fail`, `--formula`, `--location`, `--proto`, `--proto-redir`, `--show-error`, `--silent`

```text
L6: case "$1" in
L7: git) formula=git ;;
L8: python3) formula=python@3.12 ;;
L9: node) formula=node@24 ;;
L10: uv) formula=uv ;;
L11: *) exit 2 ;;
L13: case "$(/usr/bin/uname -m)" in
L14: arm64) prefix=/opt/homebrew ;;
L15: x86_64) prefix=/usr/local ;;
L16: *) exit 2 ;;
L23: /usr/bin/curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
L29: "$prefix/bin/brew" install --formula "$formula"
```

## installer/native-comms/hermes_setup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L227: if len(sys.argv)!=3:raise ValueError('arguments')
L230: result=inspect(sys.argv[1],sys.argv[2])
```

## installer/native-comms/openclaw/build.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--name-only`, `--pm-on-fail`, `--pnpm`, `--source`

```text
L19: argparse.ArgumentParser()
L19: parser.add_argument('--source',type=Path,required=True)
L20: parser.add_argument('--pnpm',type=Path,required=True)
```

## installer/spec-kit/netclaw-claw/verify.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L30: try:print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])))
```

## lab/frr-testbed/scripts/setup-gre.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--format`

```text
L24: # --- Step 0: Fix IPv6 sysctl in each container via nsenter ---
L27: PID=$(docker inspect "$CTR" --format '{{.State.Pid}}' 2>/dev/null || echo "")
L43: # --- Step 1: Host peering IPv6 address on Docker bridge ---
L64: # --- Step 2: GRE tunnel (IPv6 outer — ip6gre) ---
L72: # --- Step 3: IPv6 inner addressing on host GRE ---
L77: # --- Step 4: GRE tunnel inside Edge1 + IPv6 inner address ---
L87: # --- Step 5: Host identity route + IPv6 routes to lab networks via GRE ---
```

## lab/frr-testbed/scripts/teardown-gre.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## lab/frr-testbed/scripts/verify.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--format`

```text
L19: # --- Container health ---
L20: echo "--- Container Status ---"
L22: if docker ps --format '{{.Names}}' | grep -q "^${c}$"; then
L30: # --- OSPFv3 convergence ---
L31: echo "--- OSPFv3 Neighbors ---"
L55: # --- Loopback reachability via OSPFv3 routing table ---
L57: echo "--- Loopback Reachability (OSPFv3 routing table) ---"
L71: # --- MP-BGP IPv6 unicast convergence ---
L74: echo "--- MP-BGP IPv6 Unicast Sessions ---"
L95: # --- Route propagation ---
L96: echo "--- IPv6 Route Propagation ---"
L109: # --- GRE tunnel + eBGP to WSL NetClaw (optional) ---
L110: echo "--- GRE Tunnel (host side) ---"
L128: # --- eBGP to WSL NetClaw ---
L129: echo "--- eBGP to WSL NetClaw ---"
L138: # --- Summary ---
```

## labs/cloud/aws/spec199/bootstrap-external.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--local`, `--max-time`, `--name`, `--no-pager`, `--now`, `--proto`, `--quiet`, `--tlsv1`, `--user`, `--version`

```text
L14: case "$NC199_CLOUD" in
L15: azure) actual=$(curl -fsS --max-time 5 -H Metadata:true 'http://169.254.169.254/metadata/instance/compute/vmId?api-version=2021-02-01&format=text');;
L16: gcp) actual=$(curl -fsS --max-time 5 -H Metadata-Flavor:Google http://169.254.169.254/computeMetadata/v1/instance/id);;
L17: *) exit 2;;
L20: systemctl is-active --quiet netclaw-199-deadline.timer
L34: curl -fsSL --proto '=https' --tlsv1.2 https://get.docker.com -o /var/tmp/nc199-docker-install.sh
L37: test "$(docker --version | sed -E 's/Docker version ([0-9]+).*/\1/')" -ge 28
L38: systemctl enable --now docker
L44: curl -fsSL --proto '=https' --tlsv1.2 \
L54: as_operator systemctl --user daemon-reload
L55: as_operator systemctl --user enable --now openshell-gateway
L57: as_operator openshell gateway add https://127.0.0.1:17670 --local --name node
L73: systemctl enable --now netclaw-199-metadata-block.service
L76: docker --version
L77: as_operator openshell --version
L78: as_operator systemctl --user is-active openshell-gateway
L79: systemctl list-timers netclaw-199-deadline.timer --no-pager
```

## labs/cloud/aws/spec199/bootstrap.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--local`, `--max-time`, `--name`, `--no-pager`, `--now`, `--proto`, `--quiet`, `--tlsv1`, `--user`, `--version`

```text
L14: token=$(curl -fsS --max-time 5 -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')
L15: actual=$(curl -fsS --max-time 5 -H "X-aws-ec2-metadata-token: $token" http://169.254.169.254/latest/meta-data/instance-id)
L18: systemctl is-active --quiet netclaw-199-deadline.timer
L33: curl -fsSL --proto '=https' --tlsv1.2 https://get.docker.com -o /var/tmp/nc199-docker-install.sh
L36: test "$(docker --version | sed -E 's/Docker version ([0-9]+).*/\1/')" -ge 28
L37: systemctl enable --now docker
L43: curl -fsSL --proto '=https' --tlsv1.2 \
L53: as_operator systemctl --user daemon-reload
L54: as_operator systemctl --user enable --now openshell-gateway
L56: as_operator openshell gateway add https://127.0.0.1:17670 --local --name node
L72: systemctl enable --now netclaw-199-metadata-block.service
L75: docker --version
L76: as_operator openshell --version
L77: as_operator systemctl --user is-active openshell-gateway
L78: systemctl list-timers netclaw-199-deadline.timer --no-pager
```

## labs/cloud/aws/spec199/campaign.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--account`, `--packet`, `--root`

```text
L231: argparse.ArgumentParser(description=__doc__)
L232: parser.add_argument('verb', choices=['init', 'validate', 'reserve', 'status'])
L233: parser.add_argument('--root', required=True)
L234: parser.add_argument('--account')
L235: parser.add_argument('--packet')
```

## labs/cloud/aws/spec199/external_guard.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--root`

```text
L13: argparse.ArgumentParser()
L13: p.add_argument('--root',required=True)
```

## labs/cloud/aws/spec199/lifecycle.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cli-connect-timeout`, `--cli-input-json`, `--cli-read-timeout`, `--input`, `--no-cli-pager`, `--output`, `--profile`, `--region`, `--resource-id`, `--root`

```text
L257: argparse.ArgumentParser(description=__doc__)
L258: parser.add_argument('verb', choices=['verify-export', 'verify-absence'])
L259: parser.add_argument('--root')
L260: parser.add_argument('--input', required=True)
L261: parser.add_argument('--resource-id', action='append', required=True)
```

## labs/cloud/aws/spec199/preflight.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cli-connect-timeout`, `--cli-read-timeout`, `--expected-account`, `--filters`, `--image-ids`, `--instance-type`, `--instance-types`, `--location-type`, `--name`, `--no-cli-pager`, `--out`, `--output`, `--profile`, `--quota-code`, `--region`, `--service-code`

```text
L186: argparse.ArgumentParser(description=__doc__)
L187: parser.add_argument('--profile', required=True)
L188: parser.add_argument('--region', required=True)
L189: parser.add_argument('--instance-type', default='m7i.large')
L190: parser.add_argument('--expected-account')
L191: parser.add_argument('--out', required=True)
```

## labs/cloud/aws/spec199/qualify.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--campaign`, `--profile`, `--root`

```text
L276: argparse.ArgumentParser(description=__doc__)
L277: p.add_argument('verb',choices=['prepare-single'])
L277: p.add_argument('--campaign',required=True)
L278: p.add_argument('--root',required=True)
L278: p.add_argument('--profile',default='NetClaw')
```

## labs/cloud/aws/spec199/regional_run.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--action`, `--config`, `--export-manifest`, `--profile`, `--resource-id`, `--root`

```text
L269: argparse.ArgumentParser(description=__doc__)
L270: p.add_argument('verb',choices=['plan','apply-one','observe','retire-one','confirm-absence','verify-routes'])
L271: p.add_argument('--root',required=True)
L271: p.add_argument('--config')
L271: p.add_argument('--action')
L272: p.add_argument('--resource-id')
L272: p.add_argument('--export-manifest')
L272: p.add_argument('--profile',default='NetClaw')
```

## labs/cloud/aws/spec199/run.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--action`, `--config`, `--export-manifest`, `--profile`, `--resource-id`, `--root`

```text
L172: argparse.ArgumentParser(description=__doc__)
L173: p.add_argument('verb',choices=['plan','apply-one','observe','retire-one','status'])
L174: p.add_argument('--root',required=True)
L174: p.add_argument('--config')
L174: p.add_argument('--action')
L175: p.add_argument('--resource-id')
L175: p.add_argument('--export-manifest')
L175: p.add_argument('--profile',default='NetClaw')
```

## labs/cloud/aws/spec199/test_aws_api.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_campaign.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_cleanup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_external.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_lifecycle.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_matrix.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_network.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_preflight.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_qualify.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_regional_run.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cli-input-json`, `--region`

```text
```

## labs/cloud/aws/spec199/test_run.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/aws/spec199/test_watchdog.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/cloud/gcp/r03/host_guard.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--state-dir`

```text
L152: argparse.ArgumentParser()
L153: parser.add_argument('--config')
L154: parser.add_argument('--state-dir')
L155: parser.add_argument('action', choices=['baseline', 'activate', 'close', 'inspect'])
```

## labs/cloud/gcp/r03/project_secret.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`

```text
L110: argparse.ArgumentParser()
L111: parser.add_argument('--config', required=True)
```

## labs/cloud/gcp/r03/render_host.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--adapter`, `--config`, `--contract`, `--output`, `--state-dir`

```text
L309: argparse.ArgumentParser()
L310: parser.add_argument('--config', required=True)
L311: parser.add_argument('--output', required=True)
```

## labs/cloud/gcp/r03/review_plan.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--name`, `--private-root`, `--teardown-plan`, `--tofu`, `--variables`

```text
L65: argparse.ArgumentParser()
L66: parser.add_argument('--tofu', required=True)
L67: parser.add_argument('--variables', required=True)
L68: parser.add_argument('--private-root', required=True)
L69: parser.add_argument('--name', required=True)
L70: parser.add_argument('--teardown-plan', action='store_true')
```

## labs/cloud/gcp/r04/host_guard.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--state-dir`

```text
L169: argparse.ArgumentParser()
L170: parser.add_argument('--config')
L171: parser.add_argument('--state-dir')
L172: parser.add_argument('action', choices=['baseline', 'activate', 'close', 'inspect'])
```

## labs/cloud/gcp/r04/project_secret.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`

```text
L146: argparse.ArgumentParser()
L146: parser.add_argument('--config', required=True)
```

## labs/cloud/gcp/r04/render_host.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--adapter`, `--config`, `--contract`, `--output`, `--state-dir`

```text
L328: argparse.ArgumentParser()
L329: parser.add_argument('--config', required=True)
L330: parser.add_argument('--output', required=True)
```

## labs/cloud/gcp/r04/review_plan.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--budget-name`, `--budget-observation`, `--name`, `--private-root`, `--teardown-plan`, `--tofu`, `--variables`

```text
L67: argparse.ArgumentParser()
L68: parser.add_argument('--tofu', required=True)
L69: parser.add_argument('--variables', required=True)
L70: parser.add_argument('--private-root', required=True)
L71: parser.add_argument('--name', required=True)
L72: parser.add_argument('--teardown-plan', action='store_true')
L73: parser.add_argument('--budget-observation', required=True)
L74: parser.add_argument('--budget-name', required=True)
```

## labs/cloud/gcp/r04/run_plan.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--export-manifest`, `--review`

```text
L55: argparse.ArgumentParser()
L56: parser.add_argument('--review', required=True)
L56: parser.add_argument('--export-manifest')
L57: parser.add_argument('action', choices=('check', 'apply'))
```

## labs/cloud/gcp/r06/host_guard.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--state-dir`

```text
L172: argparse.ArgumentParser()
L173: parser.add_argument('--config')
L174: parser.add_argument('--state-dir')
L175: parser.add_argument('action', choices=['baseline', 'activate', 'close', 'inspect'])
```

## labs/cloud/gcp/r06/package_source.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dist`, `--exclude-standard`, `--node`, `--output`, `--workspace`

```text
L96: argparse.ArgumentParser()
L97: parser.add_argument('--output', required=True)
L98: parser.add_argument('--node', required=True)
```

## labs/cloud/gcp/r06/project_secret.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`

```text
L134: argparse.ArgumentParser()
L134: parser.add_argument('--config', required=True)
```

## labs/cloud/gcp/r06/render_host.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--adapter`, `--config`, `--max-old-space-size`, `--output`, `--state-dir`

```text
L226: argparse.ArgumentParser()
L227: parser.add_argument('--config', required=True)
L228: parser.add_argument('--output', required=True)
```

## labs/cloud/gcp/r06/retire.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`

```text
L101: argparse.ArgumentParser()
L102: parser.add_argument('--config', required=True)
L103: parser.add_argument('action', choices=('check', 'execute'))
```

## labs/cloud/gcp/r06/review_plan.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--budget-name`, `--budget-observation`, `--name`, `--private-root`, `--teardown-plan`, `--tofu`, `--variables`

```text
L64: argparse.ArgumentParser()
L65: parser.add_argument('--tofu', required=True)
L66: parser.add_argument('--variables', required=True)
L67: parser.add_argument('--private-root', required=True)
L68: parser.add_argument('--name', required=True)
L69: parser.add_argument('--teardown-plan', action='store_true')
L70: parser.add_argument('--budget-observation', required=True)
L71: parser.add_argument('--budget-name', required=True)
```

## labs/cloud/gcp/r06/run_plan.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--authorization`, `--export-manifest`, `--review`

```text
L55: argparse.ArgumentParser()
L56: parser.add_argument('--review', required=True)
L56: parser.add_argument('--authorization')
L56: parser.add_argument('--export-manifest')
L57: parser.add_argument('action', choices=('check', 'apply'))
```

## labs/cloud/r20a/bundle.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--address`, `--admin-password-file`, `--administrator`, `--bindings`, `--bindings-file`, `--display-name`, `--dist`, `--home`, `--host`, `--listen`, `--location`, `--name`, `--nodes`, `--origin`, `--password-file`, `--provider`, `--remote-base`, `--remote-repo`, `--revision`, `--run`, `--site`, `--team-knowledge-model`, `--team-knowledge-python`, `--workspace-model`, `--workspace-node`, `--workspace-openclaw`, `--workspace-provider-url`, `--workspace-python`, `--workspace-read-root`, `--workspace-subject`

```text
L457: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L458: p.add_subparsers(dest='cmd', required=True)
L468: g.add_argument('--nodes', type=int, required=True)
L469: g.add_argument('--host', action='append', default=[], help='per-node public name, in node order')
L470: g.add_argument('--address', action='append', default=[], help='per-node address the peers use')
L471: g.add_argument('--listen', action='append', default=[],
                   help="per-node bind address when --address is NAT'd (private address or 0.0.0.0)")
L473: g.add_argument('--location', action='append', default=[])
L474: g.add_argument('--remote-base', help='directory the VM unpacks node<i>/ into (absolute)')
L476: g.add_argument('--workspace-subject', action='append', default=[],
                   help='named account subject that gets a workspace worker on every node')
L478: g.add_argument('--remote-repo', help='NetClaw checkout on the VM (default: this one), for the no-model stub')
L479: g.add_argument('--workspace-python', default='/usr/bin/python3')
L480: g.add_argument('--workspace-node', default='/usr/bin/node')
L481: g.add_argument('--workspace-openclaw', help='harness entry point on the VM (default: the no-model stub)')
L482: g.add_argument('--workspace-read-root', action='append', default=[],
                   help='extra read-only root for the sandbox (the harness and its dependencies)')
L484: g.add_argument('--workspace-provider-url', default='http://127.0.0.1:9/v1')
L485: g.add_argument('--workspace-model', default='none')
L486: g.add_argument('--team-knowledge-python', help='encoder interpreter on the VM (enables team knowledge)')
L487: g.add_argument('--team-knowledge-model', help='staged encoder model directory on the VM')
L460: sub.add_parser(name)
L461: s.add_argument('--run', required=True)
L462: s.add_argument('--site', required=True)
L463: s.add_argument('--origin', required=True)
L464: s.add_argument('--provider', action='append', default=[], required=True)
L465: s.add_argument('--bindings')
L466: s.add_argument('--dist', default=str(REPO / 'ui/netclaw-visual/dist'))
```

## labs/cloud/r20a/campaign.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--file`, `--hours`, `--instance-termination-action`, `--json`, `--max-run-duration`, `--now`

```text
L297: argparse.ArgumentParser()
L298: ap.add_argument('--file')
L299: ap.add_argument('--now', type=float, default=None)
L300: ap.add_subparsers(dest='cmd', required=True)
L301: sub.add_parser('start')
L302: s.add_argument('phase')
L303: s.add_argument('resource')
L304: s.add_argument('rate', type=float)
L305: s.add_argument('--hours', type=float, default=1)
L306: sub.add_parser('stop')
L307: t.add_argument('phase')
L308: t.add_argument('resource')
L328: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L329: ap.add_subparsers(dest='cmd', required=True)
L330: sub.add_parser('plan').add_argument('--json', action='store_true')
L331: sub.add_parser('init')
L332: i.add_argument('window', choices=WINDOWS)
L333: i.add_argument('--hours', type=float)
L334: sub.add_parser('gate').add_argument('window')
L335: sub.add_parser('hosts').add_argument('topology', choices=HOSTS)
L340: sub.add_parser('status')
L337: sub.add_parser(name)
L338: r.add_argument('run')
L339: r.add_argument('cloud', choices=CLOUDS)
L330: sub.add_parser('plan')
L334: sub.add_parser('gate')
L335: sub.add_parser('hosts')
L343: if a.cmd == 'plan':
L347: if a.cmd == 'init':
L349: elif a.cmd == 'gate':
L351: elif a.cmd == 'hosts':
L353: elif a.cmd == 'reserve':
L355: elif a.cmd == 'release':
```

## labs/cloud/r20a/clouds.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--access`, `--account-id`, `--address`, `--address-pool`, `--admin-username`, `--allocation-id`, `--allocation-method`, `--allow`, `--attributes`, `--authentication-type`, `--backend-pool-name`, `--backend-port`, `--backend-service`, `--billing-account`, `--block-device-mappings`, `--body`, `--boot-disk-auto-delete`, `--boot-disk-size`, `--boot-disk-type`, `--budget`, `--budget-amount`, `--cell`, `--cidr`, `--count`, `--default-actions`, `--description`, `--destination-port-ranges`, `--direction`, `--disable-outbound-snat`, `--disk-controller-type`, `--display-name`, `--dry-run`, `--filter-projects`, `--filters`, `--floating-ip`, `--format`, `--frontend-ip-name`, `--frontend-port`, `--group-id`, `--group-name`, `--health-check-protocol`, `--health-checks`, `--health-checks-region`, `--image`, `--image-family`, `--image-id`, `--image-project`, `--instance-group`, `--instance-group-zone`, `--instance-ids`, `--instance-initiated-shutdown-behavior`, `--instance-termination-action`, `--instance-type`, `--instances`, `--ip-config-name`, `--ip-protocol`, `--labels`, `--lb-name`, `--load-balancer-arn`, `--load-balancer-arns`, `--load-balancing-scheme`, `--load-distribution`, `--location`, `--machine-type`, `--max-run-duration`, `--member`, `--metadata`, `--metadata-from-file`, `--metadata-options`, `--method`, `--name`, `--network`, `--nic-delete-option`, `--nic-name`, `--no-scopes`, `--no-service-account`, `--notifications-with-subscribers`, `--nsg-name`, `--nsg-rule`, `--only-show-errors`, `--os-disk-delete-option`, `--os-disk-size-gb`, `--output`, `--port`, `--ports`, `--priority`, `--probe-name`, `--project`, `--protocol`, `--public-ip-address`, `--public-ip-sku`, `--query`, `--quiet`, `--region`, `--resource-type`, `--run`, `--scheme`, `--security-group-ids`, `--security-groups`, `--session-affinity`, `--size`, `--sku`, `--source-address-prefixes`, `--source-group`, `--source-ranges`, `--ssh-key`, `--ssh-key-values`, `--storage-sku`, `--subnet-id`, `--subnets`, `--tag`, `--tag-specifications`, `--tags`, `--target-group-arn`, `--target-tags`, `--target-type`, `--targets`, `--threshold-rule`, `--time`, `--type`, `--update-labels`, `--url`, `--user-data`, `--volume-id`, `--vpc-id`, `--yes`, `--zone`

```text
L501: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L502: ap.add_argument('cloud', choices=campaign.CLOUDS)
L503: ap.add_argument('verb', choices=('up', 'lb', 'lb-down', 'down', 'inventory', 'budget'))
L504: ap.add_argument('action', nargs='?', choices=('check', 'create'))
L505: ap.add_argument('--run')
L506: ap.add_argument('--name')
L507: ap.add_argument('--cell')
L508: ap.add_argument('--region')
L509: ap.add_argument('--zone')
L510: ap.add_argument('--ssh-key')
L511: ap.add_argument('--member', action='append', default=[])
L512: ap.add_argument('--allow', action='append', default=[], help='CIDR allowed to 443 (owner /32, Keycloak /32)')
L513: ap.add_argument('--dry-run', action='store_true')
```

## labs/cloud/r20a/dns.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`

```text
L136: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L137: ap.add_argument('cmd', choices=('plan', 'apply', 'inventory', 'delete'))
L138: ap.add_argument('pairs', nargs='*')
L139: ap.add_argument('--apply', action='store_true')
L144: if a.cmd == 'plan' or (a.cmd == 'apply' and not a.apply):
L148: return 0 if a.cmd == 'plan' else 2
L149: if a.cmd == 'apply':
L151: elif a.cmd == 'inventory':
```

## labs/cloud/r20a/entra.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--body`, `--headers`, `--method`, `--query`, `--run-id`, `--url`

```text
L346: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L347: p.add_subparsers(dest='cmd', required=True)
L348: sub.add_parser('init-tenant').add_argument('file')
L349: sub.add_parser('plan')
L350: sub.add_parser('register')
L351: r.add_argument('--run-id', default='r20a-entra-' + dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d'))
L352: sub.add_parser('provider-config')
L353: sub.add_parser('redirects')
L354: sub.add_parser('membership')
L355: m.add_argument('action', choices=('add', 'remove'))
L356: m.add_argument('user', choices=USERS)
L357: m.add_argument('group')
L358: sub.add_parser('status')
L359: sub.add_parser('purge')
L348: sub.add_parser('init-tenant')
```

## labs/cloud/r20a/keycloak/admin.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--backchannel`, `--keep-refresh`, `--name`, `--redirect`

```text
L244: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L245: p.add_subparsers(dest='cmd', required=True)
L246: sub.add_parser('init-secrets')
L247: sub.add_parser('render')
L248: r.add_argument('--redirect', action='append', default=[])
L249: r.add_argument('--backchannel')
L250: sub.add_parser('discovery')
L251: sub.add_parser('provider-config')
L252: c.add_argument('--name', default='keycloak')
L253: sub.add_parser('group')
L254: g.add_argument('op', choices=('add', 'remove'))
L255: g.add_argument('user', choices=USERS)
L256: g.add_argument('group')
L259: sub.add_parser('rotate-key')
L260: sub.add_parser('backchannel').add_argument('url')
L261: sub.add_parser('probe-token')
L262: t.add_argument('user', choices=USERS)
L263: t.add_argument('--keep-refresh', action='store_true')
L264: sub.add_parser('probe-refresh').add_argument('file')
L258: sub.add_parser(name).add_argument('user', choices=USERS)
L260: sub.add_parser('backchannel')
L264: sub.add_parser('probe-refresh')
L258: sub.add_parser(name)
```

## labs/cloud/r20a/keycloak/kc.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--backchannel`, `--cacert`, `--env-file`, `--health-enabled`, `--hostname`, `--http-enabled`, `--http-host`, `--https-certificate-file`, `--https-certificate-key-file`, `--https-port`, `--import-realm`, `--label`, `--max-time`, `--name`, `--redirect`, `--user`

```text
L4: #   kc.sh up [--redirect URI]... [--backchannel URL]   start (Docker if available, else native)
L10: # (default ~/.local/share/netclaw/r20a-keycloak, mode 0700). Nothing secret is ever
L39: case "$HOST" in 127.0.0.1|localhost) ;; *[!0-9.]*) san="$san,DNS:$HOST" ;; *) san="$san,IP:$HOST" ;; esac
L64: if curl -fsS --cacert "$STATE/tls/ca.pem" "$URL/realms/netclaw-r20a/.well-known/openid-configuration" >/dev/null 2>&1; then
L75: case "$1" in
L76: --redirect) redirects+=(--redirect "$2"); shift 2 ;;
L77: --backchannel) backchannel=(--backchannel "$2"); shift 2 ;;
L78: *) die "unknown option $1" ;;
L81: [ ${#redirects[@]} -gt 0 ] || redirects=(--redirect "https://localhost:48443/auth/sso/callback/keycloak")
L82: if curl -ksS -o /dev/null --max-time 3 "$URL/" 2>/dev/null; then
L90: local opts=(start --import-realm --hostname="$URL" --http-enabled=false --https-port=8443
L91: --https-certificate-file=/tls/server.pem --https-certificate-key-file=/tls/server.key
L92: --health-enabled=true)
L96: docker run -d --name "$CONTAINER" --user "$(id -u):0" --label roadmap=R20A --label "expires=$(date -u -v+1d +%Y-%m-%dT%H:%MZ 2>/dev/null || date -u -d '+1 day' +%Y-%m-%dT%H:%MZ)" \
L97: --env-file "$STATE/bootstrap.env" -p "$BIND:$PORT:8443" \
L114: JAVA_HOME="$java" nohup "$STATE/dist/bin/kc.sh" "${native[@]/--https-port=8443/--https-port=$PORT}" \
L115: --http-host="$BIND" > "$STATE/keycloak.log" 2>&1 &
L128: case "$(cat "$STATE/mode" 2>/dev/null)" in
L129: docker) docker rm -f "$CONTAINER" >/dev/null 2>&1 || true ;;
L130: native)
L143: case "${1:-}" in
L144: up) shift; up "$@" ;;
L145: status) [ -s "$STATE/env" ] && wait_ready && echo "$STATE/env" ;;
L146: down) down ;;
L147: purge)
L149: case "$STATE" in *r20a-keycloak*) rm -rf "$STATE" ;; *) die "refusing to delete $STATE" ;; esac ;;
L150: *) sed -n '2,17p' "$0"; exit 2 ;;
```

## labs/cloud/r20a/matrix.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check`, `--deny-file`, `--spec`

```text
L164: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L165: p.add_argument('--spec', type=Path, default=SPEC)
L166: p.add_argument('--deny-file', type=Path, help='private list of real identifiers that must not appear')
L167: p.add_argument('--check', action='store_true', help='validate only; write nothing')
```

## labs/cloud/r20a/site.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--admin-password-file`, `--administrator`, `--advertise-client-urls`, `--bindings-file`, `--cert`, `--cert-file`, `--client-cert-auth`, `--config`, `--data-dir`, `--display-name`, `--election-timeout`, `--heartbeat-interval`, `--home`, `--host`, `--initial-advertise-peer-urls`, `--initial-cluster`, `--initial-cluster-state`, `--initial-cluster-token`, `--key`, `--key-file`, `--listen-client-urls`, `--listen-peer-urls`, `--log-level`, `--name`, `--node`, `--out`, `--password-file`, `--peer-cert-file`, `--peer-client-cert-auth`, `--peer-key-file`, `--peer-trusted-ca-file`, `--quota-backend-bytes`, `--repo`, `--revision`, `--timeout`, `--tls-min-version`, `--trusted-ca-file`, `--user`

```text
L369: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L370: p.add_argument('--node', required=True)
L371: p.add_subparsers(dest='cmd', required=True)
L374: sub.add_parser('run').add_argument('component', type=component)
L375: sub.add_parser('units')
L376: u.add_argument('--out', required=True)
L377: u.add_argument('--user', default='netclaw')
L378: sub.add_parser('edge-config')
L379: e.add_argument('--cert', required=True)
L380: e.add_argument('--key', required=True)
L381: e.add_argument('--host', default='0.0.0.0')
L382: sub.add_parser('bootstrap')
L383: sub.add_parser('ready')
L384: r.add_argument('--timeout', type=int, default=90)
L373: sub.add_parser(name).add_argument('components', nargs='+', type=component)
L374: sub.add_parser('run')
L373: sub.add_parser(name)
L388: if args.cmd == 'start':
L391: elif args.cmd == 'stop':
L394: elif args.cmd == 'run':
L396: elif args.cmd == 'units':
L398: elif args.cmd == 'edge-config':
L400: elif args.cmd == 'bootstrap':
L402: elif args.cmd == 'ready':
```

## labs/cloud/r20a/teardown.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--apply`, `--data-dir`, `--entra`, `--filter`, `--format`, `--inventory`, `--no-receipt`, `--region`, `--run`, `--surfaces`, `--verify-zero`, `--wait`

```text
L267: argparse.ArgumentParser(description=__doc__.splitlines()[0])
L269: mode.add_argument('--inventory', action='store_true')
L270: mode.add_argument('--apply', action='store_true')
L272: scope.add_argument('--run')
L273: scope.add_argument('--all', action='store_true')
L274: ap.add_argument('--surfaces', default=','.join(SURFACES))
L275: ap.add_argument('--entra', action='store_true', help='with --apply: purge Entra through entra.py')
L276: ap.add_argument('--verify-zero', action='store_true', help='with --inventory: Entra must be zero too')
L277: ap.add_argument('--wait', type=int, default=600, help='seconds to wait for zero after --apply')
L278: ap.add_argument('--no-receipt', action='store_true')
```

## labs/cloud/r20a/watchdog.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--run`, `--surfaces`, `--wait`

```text
L66: print(tick(sys.argv[1]))
```

## labs/ha/fenced_restore_fixture.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--filter`, `--format`, `--packet`, `--plan-sha256`, `--time`

```text
L431: argparse.ArgumentParser(description=__doc__)
L432: parser.add_argument('command',choices=('prepare',*PHASES))
L432: parser.add_argument('--packet',required=True)
L433: parser.add_argument('--plan-sha256')
```

## labs/ha/matrix.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow-owned-voter-restart`, `--evidence`, `--fixture`, `--raft-proxy-image`, `--row`

```text
L709: argparse.ArgumentParser(description=__doc__)
L710: parser.add_argument('--fixture', type=Path, required=True)
L711: parser.add_argument('--evidence', type=Path, required=True)
L712: parser.add_argument('--row', action='append', choices=ALL_ROWS, required=True)
L713: parser.add_argument('--allow-owned-voter-restart', action='store_true')
L714: parser.add_argument('--raft-proxy-image', help='Exact already-installed Python image digest from fresh proxy topology')
```

## labs/ha/personal_memory/qualify.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--etcd`, `--evidence-parent`, `--node`, `--rqlited`, `--source`

```text
L25: argparse.ArgumentParser(description=__doc__)
L26: parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[3])
L27: parser.add_argument("--etcd", type=Path, required=True)
L28: parser.add_argument("--rqlited", type=Path, required=True)
L29: parser.add_argument("--node", type=Path, required=True)
L30: parser.add_argument("--evidence-parent", type=Path, required=True)
```

## labs/ha/process_fixture.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow-owned-voter-restart`, `--config`, `--evidence`, `--fixture`

```text
L601: argparse.ArgumentParser()
L601: parser.add_subparsers(dest='command',required=True)
L602: sub.add_parser('worker')
L602: worker.add_argument('--config',type=Path,required=True)
L603: sub.add_parser('run')
L603: coordinator.add_argument('--fixture',type=Path,required=True)
L604: coordinator.add_argument('--evidence',type=Path,required=True)
L605: coordinator.add_argument('--allow-owned-voter-restart',action='store_true')
```

## labs/ha/qualify.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow-owned-voter-restart`, `--evidence`, `--fixture`, `--raft-proxy-image`, `--row`, `--suite`

```text
L174: argparse.ArgumentParser()
L175: parser.add_argument('--fixture', type=Path, required=True)
L176: parser.add_argument('--evidence', type=Path, required=True)
L177: parser.add_argument('--suite', choices=['core', 'matrix'], default='core')
L178: parser.add_argument('--row', action='append')
L179: parser.add_argument('--allow-owned-voter-restart', action='store_true')
L180: parser.add_argument('--raft-proxy-image')
```

## labs/ha/r09_hud_pack.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--ignore-scripts`, `--omit`

```text
L46: main(sys.argv[1])
```

## labs/ha/r09_member.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--base-python`, `--build`, `--contract`, `--days`, `--deployment`, `--device`, `--docker`, `--docker-host`, `--env`, `--env-manifest`, `--family`, `--flavor`, `--guard-image`, `--guard-uid`, `--hosted-model`, `--image`, `--known-hosts-file`, `--model-store`, `--model-uid`, `--name`, `--netbox-url`, `--owner-name`, `--owner-spec`, `--pyats-testbed`, `--python`, `--root`, `--skip-import-check`, `--state-dir`, `--template`, `--transport`, `--without-pip`, `--yes-network`

```text
L1012: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L1013: parser.add_subparsers(dest='action', required=True)
L1014: sub.add_parser('plan')
L1015: plan.add_argument('--flavor', choices=FLAVORS, default='ollama')
L1017: sub.add_parser(name)
L1018: p.add_argument('--root', required=True)
L1020: p.add_argument('--deployment', default=str(DEFAULT_DEPLOYMENT))
L1021: p.add_argument('--days', type=int, default=7)
L1022: p.add_argument('--flavor', choices=FLAVORS, default='ollama')
L1024: p.add_argument('--env')
L1024: p.add_argument('--build', action='store_true')
L1024: p.add_argument('--yes-network', action='store_true')
L1025: p.add_argument('--base-python', help='explicit host Python3.12 for a fresh immutable environment')
L1027: p.add_argument('--env', help='immutable pyATS venv (default: the R02 runtime on this Mac)')
L1028: p.add_argument('--device', default=PYATS_DEVICE)
L1030: p.add_argument('--env')
L1030: p.add_argument('--env-manifest')
L1031: p.add_argument('--base-python', help='explicit host Python3.12 for a fresh immutable environment')
L1032: p.add_argument('--build', action='store_true')
L1032: p.add_argument('--yes-network', action='store_true')
L1034: p.add_argument('--template')
L1035: p.add_argument('--netbox-url', help='https origin (default: $NETBOX_URL); NetBox flavor only')
L1036: p.add_argument('--hosted-model', default=HOSTED_MODEL, help='NetBox flavor; default is the model the existing guard image pins')
L1037: p.add_argument('--guard-image', help='sha256 digest of a rebuilt guard image (required for any other model)')
L1038: p.add_argument('--pyats-testbed', help='owner testbed with the device and reviewed credentials (default: repo testbed/testbed.yaml); pyATS flavor')
L1039: p.add_argument('--known-hosts-file', help='pre-scanned known_hosts for the device (default: ssh-keyscan now); pyATS flavor')
L1041: p.add_argument('--skip-import-check', action='store_true')
L438: python, home, source, policy, origin = sys.argv[1:6]
L554: sys.path.insert(0, sys.argv[1])
L559: p.validate_native_policy({'devices': {sys.argv[2]: {'os': 'iosxe', 'platform': 'iol'}}}, sys.argv[2])
```

## labs/ha/r09_prepare.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--days`, `--node`, `--organization`, `--private-member-endpoints`, `--root`, `--sandbox`, `--state-dir`, `--witness`

```text
L332: argparse.ArgumentParser(description=__doc__)
L333: parser.add_subparsers(dest='action', required=True)
L334: sub.add_parser('prepare')
L335: p.add_argument('--root', required=True)
L336: p.add_argument('--node', action='append', required=True, help='code=internal_ip,public_ip')
L337: p.add_argument('--witness', help='code=internal_ip[,public_ip]: etcd-only third voter host')
L338: p.add_argument('--state-dir', default=VM_STATE, help='state directory the node sees (sandbox: /sandbox/nc182)')
L339: p.add_argument('--sandbox', action='store_true', help='emit the loopback listen block for OpenShell sandboxes')
L340: p.add_argument('--private-member-endpoints', action='store_true', help='sign RFC1918 member routes; HTTPS remains public')
L341: p.add_argument('--organization', default='nc182-r09')
L342: p.add_argument('--days', type=int, default=7)
L343: sub.add_parser('refreeze')
L344: r.add_argument('--root', required=True)
```

## labs/ha/r09_vm_finalize.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--bundle`, `--refreeze`, `--source-manifest-file`, `--source-manifest-sha256`, `--source-tar`

```text
L64: argparse.ArgumentParser()
L65: parser.add_argument('--source-tar', required=True)
L66: parser.add_argument('--bundle', required=True)
L67: parser.add_argument('--source-manifest-sha256', required=True)
L68: parser.add_argument('--source-manifest-file', required=True)
L69: parser.add_argument('--refreeze', action='store_true')
```

## labs/ha/r09_vm_hud.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cert`, `--hud-tar`, `--ignore-scripts`, `--key`, `--no-audit`, `--no-fund`, `--omit`

```text
L33: argparse.ArgumentParser()
L34: parser.add_argument('--hud-tar', required=True)
L35: parser.add_argument('--cert', required=True)
L36: parser.add_argument('--key', required=True)
```

## labs/ha/r09_vm_source.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--source-manifest-file`, `--source-manifest-sha256`, `--source-tar`

```text
L44: argparse.ArgumentParser()
L45: parser.add_argument('--source-tar', required=True)
L46: parser.add_argument('--source-manifest-file', required=True)
L47: parser.add_argument('--source-manifest-sha256', required=True)
```

## labs/ha/r09_workspace.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--border-home`, `--conversation-home`, `--features`, `--format`, `--gateway-port`, `--ingress-port`, `--installation-id`, `--model`, `--out`, `--out-dir`, `--ref`, `--upstream-port`, `--verify`

```text
L166: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L167: parser.add_subparsers(dest='action', required=True)
L168: sub.add_parser('render')
L169: r.add_argument('--installation-id', required=True)
L170: r.add_argument('--border-home', default='/var/lib/nc182/home')
L171: r.add_argument('--conversation-home', default='/var/lib/nc182ws/home')
L172: r.add_argument('--upstream-port', type=int, default=3001)
L173: r.add_argument('--ingress-port', type=int, default=443)
L174: r.add_argument('--gateway-port', type=int, default=18789)
L175: r.add_argument('--model', default='anthropic/claude-sonnet-4-6')
L176: r.add_argument('--features', nargs='+')
L177: r.add_argument('--out-dir', required=True)
L178: sub.add_parser('pack')
L179: k.add_argument('--ref', default='HEAD')
L180: k.add_argument('--out', required=True)
L181: sub.add_parser('features')
```

## labs/ha/r09a_defenseclaw.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--node`, `--out`, `--provider`

```text
L130: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L131: parser.add_subparsers(dest='action', required=True)
L132: sub.add_parser('render')
L133: r.add_argument('--out', required=True)
L134: sub.add_parser('spec')
L135: s.add_argument('--node', required=True)
```

## labs/ha/r09a_guard_up.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--accept-risk`, `--anthropic-api-key`, `--auth-choice`, `--connector`, `--flow`, `--gateway-auth`, `--gateway-bind`, `--gateway-port`, `--gateway-token`, `--mode`, `--non-interactive`, `--skip-channels`, `--skip-daemon`, `--skip-health`, `--skip-install`, `--skip-search`, `--skip-skills`, `--skip-ui`, `--strict-json`, `--yes`

```text
L11: [ -f /sandbox/.defenseclaw/audit.db ] || defenseclaw init --non-interactive --yes --skip-install >/dev/null 2>&1
L13: openclaw onboard --non-interactive --accept-risk --auth-choice apiKey --anthropic-api-key "$ANTHROPIC_API_KEY" --flow manual \
L14: --gateway-auth token --gateway-token "ocgw-$(head -c 8 /dev/urandom | od -An -tx1 | tr -d ' \n')" --gateway-bind loopback --gateway-port 18789 \
L15: --skip-channels --skip-skills --skip-health --skip-daemon --skip-search --skip-ui >/dev/null 2>&1
L17: defenseclaw setup guardrail --connector openclaw --mode action --non-interactive >/dev/null 2>&1
L20: openclaw config set models.providers.anthropic '{"api":"anthropic-messages","baseUrl":"https://api.anthropic.com","models":[{"id":"claude-sonnet-4-6","name":"claude-sonnet-4-6"}]}' --strict-json >/dev/null 2>&1
```

## labs/ha/r09a_hudcall.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L21: code, route = sys.argv[1], sys.argv[2]
```

## labs/ha/r09a_image.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--base-image`, `--connector`, `--hud-tar`, `--ignore-scripts`, `--no-audit`, `--no-cache-dir`, `--no-fund`, `--no-install-recommends`, `--omit`, `--out`, `--prefix`, `--proto`, `--require-inputs`, `--source-manifest`, `--source-tar`, `--strip-components`, `--tlsv1`, `--version`, `--workspace-tar`, `--yes`

```text
L224: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L225: parser.add_subparsers(dest='action', required=True)
L226: sub.add_parser('context')
L227: c.add_argument('--out', required=True)
L228: c.add_argument('--source-tar')
L229: c.add_argument('--source-manifest')
L230: c.add_argument('--hud-tar')
L231: c.add_argument('--workspace-tar')
L232: c.add_argument('--base-image', default=PY_BASE_IMAGE)
L233: c.add_argument('--require-inputs', action='store_true')
```

## labs/ha/r09a_negative.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dry-run`, `--member-addr`, `--only`, `--openshell`, `--out`, `--sandbox`

```text
L154: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L155: parser.add_subparsers(dest="action", required=True)
L156: sub.add_parser("list")
L157: sub.add_parser("run")
L158: r.add_argument("--sandbox", required=True)
L159: r.add_argument("--out", required=True)
L160: r.add_argument("--member-addr", default="198.51.100.7:7444")
L161: r.add_argument("--only", default="")
L162: r.add_argument("--dry-run", action="store_true")
L163: r.add_argument("--openshell", default="openshell")
```

## labs/ha/r09a_node_run.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--contract`

```text
```

## labs/ha/r09a_payload.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--code`, `--dns`, `--policy-dir`, `--root`

```text
L54: argparse.ArgumentParser()
L55: parser.add_argument('--root', required=True)
L56: parser.add_argument('--code', required=True)
L57: parser.add_argument('--dns', required=True)
L58: parser.add_argument('--policy-dir')
```

## labs/ha/r09a_policy.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--node-spec`, `--out`

```text
L306: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L307: parser.add_subparsers(dest='action', required=True)
L308: sub.add_parser('render')
L309: r.add_argument('--node-spec', required=True)
L310: r.add_argument('--out', required=True)
L311: sub.add_parser('validate')
L312: v.add_argument('policy')
```

## labs/ha/r09a_probe.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--watch`

```text
L34: watch = float(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == '--watch' else 0
```

## labs/ha/r10_cleanup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--export`, `--format`, `--global`, `--no-wait`, `--project`, `--quiet`, `--region`, `--subscription`, `--tag`, `--yes`, `--zone`

```text
L111: argparse.ArgumentParser(description=__doc__)
L112: ap.add_argument('manifest', type=Path)
L113: ap.add_argument('--export', type=Path, required=True)
L114: ap.add_argument('--apply', action='store_true')
```

## labs/ha/r10_dns_cleanup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L10: argparse.ArgumentParser(description=__doc__)
L11: p.add_argument('generation', type=Path)
```

## labs/ha/r10_group.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--code`, `--label`, `--local-root`, `--members`, `--node`, `--nodes`, `--out`, `--peer-root`, `--peer-summary`, `--project`, `--provider`, `--run-date`, `--tools`, `--vm-prefix`

```text
L138: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L139: ap.add_argument('verb', choices=('node-spec', 'prepare-args', 'peer-config'))
L140: ap.add_argument('--provider', choices=('azure', 'gcp'))
L141: ap.add_argument('--run-date')
L141: ap.add_argument('--nodes')
L141: ap.add_argument('--code')
L142: ap.add_argument('--project')
L142: ap.add_argument('--vm-prefix')
L143: ap.add_argument('--peer-summary', action='append', default=[])
L144: ap.add_argument('--local-root')
L144: ap.add_argument('--peer-root', action='append', default=[])
L144: ap.add_argument('--label', action='append', default=[])
L145: ap.add_argument('--out')
L145: ap.add_argument('--members', nargs='*', default=['*'])
L145: ap.add_argument('--tools', nargs='*', default=['*'])
```

## labs/ha/r10_ledger.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--file`, `--hours`, `--now`

```text
L73: argparse.ArgumentParser()
L74: ap.add_argument('--file', default=DEFAULT)
L75: ap.add_argument('--now', type=float, default=None, help='test hook')
L76: ap.add_subparsers(dest='cmd', required=True)
L77: sub.add_parser('start')
L77: s.add_argument('phase')
L77: s.add_argument('resource')
L77: s.add_argument('rate', type=float)
L78: s.add_argument('--hours', type=float, default=1)
L79: sub.add_parser('stop')
L79: t.add_argument('phase')
L79: t.add_argument('resource')
L80: sub.add_parser('status')
L80: sub.add_parser('approve-over-pause')
L81: sub.add_parser('charge')
L81: c.add_argument('phase')
L81: c.add_argument('resource')
L81: c.add_argument('usd', type=float)
L4: usage: r10_ledger.py [--file F] start <phase> <resource> <usd_per_hour> | stop <phase> <resource> | status | approve-over-pause
L90: if a.cmd == 'start':
L99: elif a.cmd == 'charge':
L106: elif a.cmd == 'stop':
L112: elif a.cmd == 'approve-over-pause':
```

## labs/ha/r10_node_run.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--port`

```text
```

## labs/ha/r10_ops.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--code`, `--codes`, `--gen`, `--gen-peer`, `--get`, `--members`, `--out`, `--out-dir`, `--scope`, `--timeout`, `--warm-netbox`

```text
L157: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L158: parser.add_argument('verb', choices=('catalog', 'op', 'sweep', 'matrix'))
L159: parser.add_argument('--gen', required=True)
L159: parser.add_argument('--codes', default='nne1,ew1,ase1')
L160: parser.add_argument('--code')
L160: parser.add_argument('--members', default='')
L160: parser.add_argument('--out')
L160: parser.add_argument('--out-dir')
L161: parser.add_argument('--gen-peer', help='matrix: the OTHER group generation dir')
L161: parser.add_argument('--scope', default='both', choices=('local', 'cross', 'both'))
L162: parser.add_argument('--timeout', type=int, default=300)
L162: parser.add_argument('--warm-netbox', action='store_true')
```

## labs/ha/r10_payload.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--code`, `--dns`, `--guard-config`, `--peer-dir`, `--policy-dir`, `--region`, `--root`, `--workspace-config`

```text
L51: argparse.ArgumentParser()
L52: p.add_argument('--root', required=True)
L52: p.add_argument('--code', required=True)
L53: p.add_argument('--dns', required=True)
L53: p.add_argument('--policy-dir')
L54: p.add_argument('--guard-config')
L54: p.add_argument('--workspace-config')
L54: p.add_argument('--peer-dir')
L55: p.add_argument('--region', help='observed cloud region for posture display only')
```

## labs/ha/r10_preflight.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--admin-username`, `--authentication-type`, `--disk-gb`, `--env`, `--image`, `--json`, `--method`, `--nsg-rule`, `--os-disk-size-gb`, `--probe`, `--regions`, `--size`, `--ssh-key-values`, `--ssh-public-key`, `--storage-sku`, `--url`, `--validate`, `--validation-group`

```text
L145: argparse.ArgumentParser()
L146: ap.add_argument('--json', action='store_true')
L147: ap.add_argument('--regions', default=','.join(REGIONS))
L148: ap.add_argument('--env', action='append', default=None, help='env file to inspect (repeatable); default: ~/.openclaw/.env and the repo .env')
L149: ap.add_argument('--size', help='exact intended size; no silent fallback')
L150: ap.add_argument('--image', default=FULL_BORDER_IMAGE)
L151: ap.add_argument('--disk-gb', type=int, default=40)
L152: ap.add_argument('--probe', action='store_true', help='validate template without deploying')
L153: ap.add_argument('--validation-group', help='existing resource group used only as validation context')
L154: ap.add_argument('--ssh-public-key', default=os.path.expanduser('~/.ssh/nc198_azure.pub'))
L5: usage: r10_preflight.py [--json] [--regions canadacentral,westeurope,southeastasia]
L40: """usage: `az vm list-usage` output. Returns min free vCPUs across regional total and the size family."""
```

## labs/ha/r10_prepare.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--sandbox`

```text
L14: r09_prepare.ETCD_CLIENT_PORT = 12379 if '--sandbox' in sys.argv else 2379
```

## labs/ha/r10_processes.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--contract`, `--root`

```text
L68: argparse.ArgumentParser(description=__doc__)
L69: parser.add_argument('--root', required=True)
```

## labs/ha/r10_watchdog.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check`, `--filter`, `--format`, `--no-wait`, `--project`, `--quiet`, `--region`, `--subscription`, `--yes`, `--zone`

```text
L66: argparse.ArgumentParser()
L67: ap.add_argument('manifest')
L68: ap.add_argument('--check', action='store_true')
```

## labs/ha/raft_proxy.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/ha/real_instrument.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--operation-id`, `--param`

```text
L552: argparse.ArgumentParser(description='Qualification-only REAL instrumentation helper (arm/release/create-config).')
L553: parser.add_subparsers(dest='command', required=True)
L554: commands.add_parser('arm')
L554: sub.add_argument('--config', required=True)
L554: sub.add_argument('--operation-id', required=True)
L555: commands.add_parser('release')
L555: sub.add_argument('--config', required=True)
L556: commands.add_parser('create-config')
L558: sub.add_argument('--param', action='append', default=[], help='name=integer or name=text')
L557: sub.add_argument('--' + name, required=True)
```

## labs/ha/real_proxies.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--border`, `--control`, `--direction`, `--forwarder`, `--generation`, `--ms`, `--python`, `--spec`, `--voter`

```text
L380: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L381: parser.add_subparsers(dest='command', required=True)
L383: commands.add_parser(name)
L383: sub.add_argument('--control', required=True)
L385: sub.add_argument('--forwarder', action='append', default=[])
L385: sub.add_argument('--border', type=int)
L386: sub.add_argument('--voter', type=int)
L386: sub.add_argument('--all', action='store_true')
L387: sub.add_argument('--direction', choices=('both', 'request', 'response'), default='both')
L388: sub.add_argument('--ms', type=int, required=True)
L389: sub.add_argument('--generation', type=int, required=True)
L390: sub.add_argument('--python')
L242: 'argv': sys.argv, 'control': str(self.control), 'spec_sha256': hashlib.sha256(canonical(self.spec)).hexdigest(),
```

## labs/ha/real_restore.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--artifact`, `--export-dir`, `--filter`, `--first-claim-file`, `--format`, `--later-evidence-file`, `--plan-sha256`, `--root`, `--time`, `--unknown-claim-file`

```text
L434: argparse.ArgumentParser(description=__doc__)
L435: parser.add_argument('command', choices=('plan', *PHASES))
L436: parser.add_argument('--root')
L436: parser.add_argument('--plan-sha256')
L437: parser.add_argument('--first-claim-file')
L437: parser.add_argument('--unknown-claim-file')
L438: parser.add_argument('--later-evidence-file')
L439: parser.add_argument('--artifact', action='append', default=[])
L439: parser.add_argument('--export-dir', action='append', default=[])
```

## labs/ha/real_role_launcher.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--contract`, `--instrument-config`

```text
L49: argparse.ArgumentParser(description=__doc__)
L50: parser.add_argument('--contract', required=True)
L51: parser.add_argument('--instrument-config', required=True)
L52: parser.add_argument('action', choices=('validate', 'run', 'stage2'))
L53: parser.add_argument('daemon_marker', nargs='?')
L42: sys.argv = [str(DAEMON)]
L73: sys.argv = [str(CONTROL), 'run']
```

## labs/ha/real_runtime.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--claim-file`, `--contract`, `--destination`, `--instrument-config`, `--node`, `--operation-id`, `--plan`, `--review-file`, `--role`, `--root`, `--surface`

```text
L818: argparse.ArgumentParser(description=__doc__)
L819: parser.add_subparsers(dest='command', required=True)
L820: commands.add_parser('prepare')
L820: sub.add_argument('--plan', required=True)
L823: commands.add_parser(name)
L823: sub.add_argument('--root', required=True)
L824: sub.add_argument('--role', choices=('border0', 'border1', 'border2', 'member'), required=True)
L825: sub.add_argument('--instrument-config')
L826: sub.add_argument('--destination', required=True)
L827: sub.add_argument('--node', choices=('border0', 'border1', 'border2'), required=True)
L828: sub.add_argument('--review-file', required=True)
L830: sub.add_argument('--surface', choices=('hud', 'vscode', 'mobile'), required=True)
L830: sub.add_argument('--destination', required=True)
L831: sub.add_argument('--operation-id', required=True)
L832: sub.add_argument('--claim-file', required=True)
L832: sub.add_argument('--destination', required=True)
```

## labs/ha/recovery_lab.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--anchor-certificate-file`, `--anchor-key-id`, `--config-file`, `--config-sha256`, `--exports-file`, `--host-certificate-file`, `--host-private-key-file`, `--manifest-file`, `--new-manifest-file`, `--out`, `--owner`, `--pid`, `--root`, `--snapshot-file`, `--subjects-file`

```text
L39: argparse.ArgumentParser(description=__doc__)
L40: p.add_argument('command', choices=['plan', 'process-identity', 'capture', 'issue', 'verify-restored'])
L41: p.add_argument('--root')
L41: p.add_argument('--manifest-file')
L41: p.add_argument('--new-manifest-file')
L42: p.add_argument('--anchor-certificate-file')
L42: p.add_argument('--anchor-key-id')
L43: p.add_argument('--host-certificate-file')
L43: p.add_argument('--host-private-key-file')
L44: p.add_argument('--owner')
L44: p.add_argument('--subjects-file')
L44: p.add_argument('--pid', type=int)
L45: p.add_argument('--snapshot-file')
L45: p.add_argument('--exports-file')
L46: p.add_argument('--config-file')
L46: p.add_argument('--config-sha256')
L46: p.add_argument('--out')
```

## labs/ha/team_knowledge/qualify.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L299: argparse.ArgumentParser(description=__doc__)
L301: args.add_argument('--' + name, type=Path, required=True)
```

## labs/ha/test_r10_build_group.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dry-run`, `--gcp-firewall`, `--gcp-project`, `--sandbox`

```text
```

## labs/ha/test_r10_cleanup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/ha/test_r10_driver.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dry-run`, `--location`, `--name`, `--project`, `--source-address-prefixes`, `--tunnel-through-iap`, `--yes`, `--zone`

```text
```

## labs/ha/test_r10_group.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--code`, `--node`, `--nodes`, `--provider`, `--run-date`

```text
```

## labs/ha/test_r10_ledger.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--file`, `--hours`, `--now`

```text
L53: processes = [subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for cmd in commands]
```

## labs/ha/test_r10_preflight.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## labs/ha/test_r10_processes.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--contract`, `--extra`

```text
```

## labs/ha/wire_recovery_fixture.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--evidence`, `--fixture`

```text
L845: argparse.ArgumentParser(description=__doc__)
L845: parser.add_argument('command',choices=('worker','run'))
L846: parser.add_argument('--config')
L846: parser.add_argument('--fixture')
L846: parser.add_argument('--evidence')
```

## labs/multivendor-r1/frr-ssh/start.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--env-file`

```text
L2: # Spec 211 F-031: the netops SSH password is supplied at run time (docker run --env-file),
```

## labs/ollama/artifacts.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--architecture`, `--cpu-directory`, `--destination`, `--source-store`

```text
L132: argparse.ArgumentParser(description=__doc__)
L133: parser.add_argument('--source-store', type=Path, required=True)
L134: parser.add_argument('--cpu-directory', type=Path, required=True)
L135: parser.add_argument('--architecture', choices=['arm64', 'amd64'], required=True)
L136: parser.add_argument('--destination', type=Path, required=True)
```

## labs/ollama/qualify.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cap-drop`, `--config`, `--cpus`, `--detach`, `--docker`, `--docker-host`, `--entrypoint`, `--env`, `--family`, `--guard-uid`, `--host`, `--image`, `--internal`, `--label`, `--log-driver`, `--log-opt`, `--memory`, `--memory-swap`, `--model-store`, `--model-uid`, `--mount`, `--name`, `--network`, `--owner-name`, `--owner-spec`, `--pids-limit`, `--privileged`, `--read-only`, `--security-opt`, `--state-dir`, `--subnet`, `--time`, `--tmpfs`, `--user`

```text
L337: argparse.ArgumentParser(description=__doc__)
L337: parser.add_subparsers(dest='action',required=True)
L339: commands.add_parser(action)
L339: sub.add_argument('--docker',required=True)
L339: sub.add_argument('--docker-host',required=True)
L339: sub.add_argument('--state-dir',required=True)
L340: sub.add_argument('--owner-spec',type=int,choices=(176,179,199,201),default=176)
L341: sub.add_argument('--owner-name')
L343: sub.add_argument('--image',required=True)
L343: sub.add_argument('--model-store',required=True)
L343: sub.add_argument('--name',required=True)
L344: sub.add_argument('--family',type=int,choices=(4,6),required=True)
L344: sub.add_argument('--guard-uid',type=int,required=True)
L344: sub.add_argument('--model-uid',type=int,required=True)
L165: host,nonce=sys.argv[1:]
L173: nonce=sys.argv[1]
L256: local_probe = "import json,sys,urllib.request; print(json.dumps({'positive_control':urllib.request.urlopen('http://127.0.0.1:4000/',timeout=1).read(256).decode()==sys.argv[1]}))"
```

## mcp-servers/analysis-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/anta-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/auvik-mcp/auvik_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/azure-network-mcp/azure_network_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/batfish-mcp/batfish_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/bgp-intel-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/catc-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/cisco-psirt-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/claroty-mcp/claroty_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/convergence-read-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/document-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/eve-ng-mcp-server/eve_ng_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/eve-ng-mcp-server/tests/test_211_eve_hardening.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/eve-ng-mcp-server/tests/test_eve_live_health.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--fail-fast`, `--mutating`, `--target`

```text
L49: argparse.ArgumentParser(add_help=False)
L50: parser.add_argument("--target", choices=("local", "external", "both"), default=os.getenv("EVE_HEALTH_TARGET", "local"))
L286: argparse.ArgumentParser(description="Fast live EVE-NG MCP operation health diagnostics")
L287: parser.add_argument("--target", choices=("local", "external", "both"), default=TARGET, help="EVE profile to test (default: local)")
L288: parser.add_argument("--mutating", action="store_true", help="run reversible start/stop and config set/wipe checks")
L289: parser.add_argument("--fail-fast", action="store_true", help="stop after the first failed capability")
```

## mcp-servers/eve-ng-mcp-server/tests/test_eve_skills_smoke.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--help`

```text
```

## mcp-servers/fortinet-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/genie-worlds-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/gnmi-mcp/gnmi_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/gns3-mcp-server/gns3_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/gns3-mcp-server/tests/test_gns3_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/greynoise-community-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/halo-mcp/halo_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/hermes-hud-mcp/federation_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/hermes-hud-mcp/hermes_api.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`, `--installation`, `--namespace`, `--port`, `--source`

```text
L164: argparse.ArgumentParser()
L164: parser.add_argument('--home',required=True)
L164: parser.add_argument('--source',required=True)
L164: parser.add_argument('--installation',required=True)
L164: parser.add_argument('--port',type=int,default=8643)
L165: parser.add_argument('--namespace',choices=('hud','federation'),default='hud')
```

## mcp-servers/hermes-hud-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/image-style-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/ipfix-mcp/ipfix_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/jev-mcp/audit_worker.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/jev-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--env-file`, `--read-task-id`, `--status`

```text
L113: argparse.ArgumentParser(description=__doc__)
L114: parser.add_argument("--status", action="store_true", help="Print secret-free local status without inference")
L115: parser.add_argument("--env-file", metavar="PATH", help="Load allowlisted literal Jev settings from this operator-selected environment file")
L116: parser.add_argument("--read-task-id", help="Operator-owned task binding for a read-only assessment process; never a model argument")
```

## mcp-servers/memory-mcp/memory_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/multivendor-cli-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/n2n-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/nautobot-golden-config-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/nautobot-mcp-v2/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/nautobot-routing-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/netclaw-dot-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/netconverter-mcp/bounded_terminal.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L16: if len(sys.argv)<2:return 2
L17: child=subprocess.Popen(sys.argv[1:],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
```

## mcp-servers/netconverter-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--env-file`, `--status`

```text
L181: argparse.ArgumentParser(description=__doc__)
L182: parser.add_argument('--env-file')
L182: parser.add_argument('--status',action='store_true')
```

## mcp-servers/nsm-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/ollama-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/packet-buddy-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/protocol-mcp/bgp-daemon-v2.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--break-system-packages`, `--edge`

```text
```

## mcp-servers/protocol-mcp/bgp-daemon.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/protocol-mcp/bgp/federation/ha/model_transport.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--host`, `--interactive`, `--user`

```text
```

## mcp-servers/protocol-mcp/bgp/federation/human_entry.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L115: if installation_role(sys.argv[1]) == 'member' or os.environ.get('N2N_ROLE') == 'member':
```

## mcp-servers/protocol-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/rag-mcp/rag_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/redfish-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/result-analysis-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/snmptrap-mcp/snmptrap_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/suzieq-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/syslog-mcp/syslog_mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/tavus-pal-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/topology-diagram-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/tts-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/twilio-voice-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/twilio-voice-mcp/webhook_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L12: Usage:
```

## mcp-servers/twitter-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L2095: for cmd in self_commands:
```

## mcp-servers/worldlabs-marble-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## mcp-servers/zoom-rtms-mcp/server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/dev/add-skill-licenses.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--add-frontmatter`, `--dry-run`, `--license`, `--path`

```text
L184: argparse.ArgumentParser(description="Add missing license fields to skill files")
L185: parser.add_argument("--dry-run", action="store_true", help="Show what would change")
L186: parser.add_argument("--license", default="Apache-2.0", type=valid_license,
                        help="SPDX license identifier (default: Apache-2.0)")
L188: parser.add_argument("--path", default=None, help="Path to skills directory")
L189: parser.add_argument("--add-frontmatter", action="store_true", help="Add frontmatter to files without it")
L7: Usage:
```

## scripts/apply-fastmcp-patches.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check`, `--component`, `--root`

```text
L88: argparse.ArgumentParser(description=__doc__)
L89: parser.add_argument('--root', type=Path, default=ROOT)
L90: parser.add_argument('--component', required=True)
L91: parser.add_argument('--check', action='store_true')
```

## scripts/apply-subnet-summary.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L65: argparse.ArgumentParser(description=__doc__)
L65: parser.add_argument('root')
```

## scripts/blender-mcp.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/enterprise/border-harden.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--agent`, `--all`, `--apply`, `--batch-file`, `--create-home`, `--dry-run`, `--json`, `--no-install-recommends`, `--shell`, `--skip-image-check`, `--user`

```text
L280: argparse.ArgumentParser(description="Opt-in OpenClaw Border hardening (spec 165).")
L282: mode.add_argument("--dry-run", action="store_true", default=True,
                      help="show the plan and OpenClaw's dry-run result without writing (default)")
L284: mode.add_argument("--apply", action="store_true",
                      help="validate with OpenClaw, write the change, then run `openclaw config validate`")
L286: parser.add_argument("--skip-image-check", action="store_true",
                        help="do not require the sandbox image to exist locally")
L288: parser.add_argument("--agent", default="main",
                        help="agent id used in the verification hint (default: main)")
L28: Usage:
```

## scripts/dev/build-catalog.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--check`

```text
L26: if (process.argv.includes('--check')) {
```

## scripts/build-catalog.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check`

```text
L114: argparse.ArgumentParser(description=__doc__)
L115: parser.add_argument('--check', action='store_true')
```

## scripts/build-hud-reference.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--edge`, `--exclude-standard`, `--help`, `--others`, `--server`, `--tui`, `--watch`

```text
L43: if re.search(r'sys\.argv|Usage:|usage:|cmd ==|cmd in ',line):
L49: if re.search(r'(^\s*#.*(?:netclaw|--|Usage)|Usage:|case .* in|^\s*[\w|*-]+\)|--[\w-]+)',line):
L71: 'declarations':[{'line':n,'declaration':line.strip()} for n,line in enumerate(source.splitlines(),1) if re.search(r'process\.argv|Usage:|usage:',line)],
```

## scripts/pal/build-pal-avatars.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--background`, `--factory-startup`, `--python`

```text
```

## scripts/enterprise/capture-named-description.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`, `--output`, `--request-file`

```text
L19: argparse.ArgumentParser(description=__doc__)
L20: parser.add_argument('--home', required=True, type=Path, help='Installed member runtime home')
L21: parser.add_argument('--request-file', required=True, type=Path, help='Private JSON containing device, interface and after')
L22: parser.add_argument('--output', required=True, type=Path, help='New file in a private directory')
```

## scripts/dev/check-catalog-links.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--base-ref`, `--ids`, `--output`, `--syntax-only`

```text
L55: argparse.ArgumentParser(description=__doc__)
L56: parser.add_argument('--output', type=Path)
L57: parser.add_argument('--ids', default='')
L58: parser.add_argument('--syntax-only', action='store_true')
L59: parser.add_argument('--base-ref', help='PR base commit: check newly introduced public URLs only')
```

## scripts/dev/check-catalog-metadata.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/dev/check-comms-catalog.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/check-dependency-pins.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`, `--warn-only`

```text
L353: argparse.ArgumentParser(description=__doc__.split("\n")[0])
L354: ap.add_argument("--json", action="store_true", dest="as_json")
L355: ap.add_argument("--warn-only", action="store_true")
```

## scripts/dev/check-fastmcp-compat.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--catalogs`, `--probe`, `--python`

```text
L150: argparse.ArgumentParser(description=__doc__)
L151: parser.add_argument('--catalogs', type=Path, help='Run offline discovery and write evidence JSON')
L152: parser.add_argument('--python', default=sys.executable)
L153: parser.add_argument('--probe', help=argparse.SUPPRESS)
```

## scripts/dev/check-fastmcp-external.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--components`, `--output`, `--python`, `--sources`, `--worker`

```text
L103: argparse.ArgumentParser(description=__doc__)
L104: parser.add_argument('--sources',type=Path,required=True)
L105: parser.add_argument('--python',default=sys.executable)
L106: parser.add_argument('--output',type=Path)
L107: parser.add_argument('--worker',choices=ENTRIES)
L108: parser.add_argument('--components',nargs='+',choices=ENTRIES)
L64: sys.argv=[str(base/source) if source else name]
```

## scripts/dev/check-mcp-portability.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--json`, `--repo`, `--warn-only`

```text
L133: argparse.ArgumentParser(description=__doc__.split("\n")[0])
L134: parser.add_argument("--config", default=DEFAULT_CONFIG,
                        help="path to openclaw.json (default: repo config)")
L136: parser.add_argument("--repo", default=REPO_ROOT,
                        help="repository root used to resolve relative paths")
L138: parser.add_argument("--warn-only", action="store_true",
                        help="print findings but always exit 0")
L140: parser.add_argument("--json", action="store_true", dest="as_json",
                        help="emit machine-readable results")
```

## scripts/dev/check-mcp-tasks.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--catalogs`

```text
L58: argparse.ArgumentParser(description=__doc__)
L59: parser.add_argument('--catalogs',type=Path,help='fresh check-fastmcp-compat.py JSON evidence')
```

## scripts/dev/check-meraki-capability-ids.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--warn-only`

```text
L108: argparse.ArgumentParser(description=__doc__)
L109: ap.add_argument("--warn-only", action="store_true", help="report findings but exit 0")
```

## scripts/dev/check-mobile-bundle.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L34: argparse.ArgumentParser(description=__doc__)
L35: parser.add_argument('app', type=Path)
```

## scripts/dev/check-package-references.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--refresh`, `--warn-only`

```text
L184: argparse.ArgumentParser(description=__doc__)
L185: ap.add_argument("--warn-only", action="store_true", help="report findings but exit 0")
L186: ap.add_argument("--refresh", action="store_true",
                    help="re-query the registries and rewrite the manifest (needs network)")
```

## scripts/dev/check-server-startup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--directory`, `--only`, `--warn-only`, `--with`

```text
L236: argparse.ArgumentParser(description=__doc__)
L237: ap.add_argument("--warn-only", action="store_true",
                    help="report findings but exit 0")
L239: ap.add_argument("--only", help="check a single server by name")
L242: ap.add_argument("--config", default=CONFIG,
                    help=f"registration file to read (default: {CONFIG})")
L184: if cmd in ("npx", "uvx", "docker", "node", "npm") and not shutil.which(cmd):
```

## scripts/dev/check-skill-limits.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`, `--policy`, `--skills-dir`, `--warn-only`

```text
L17: argparse.ArgumentParser(description=__doc__)
L18: parser.add_argument("--skills-dir", type=Path)
L19: parser.add_argument("--policy", type=Path)
L20: parser.add_argument("--warn-only", action="store_true")
L21: parser.add_argument("--json", action="store_true", dest="as_json")
```

## scripts/integrations/checkpoint-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--version`

```text
L44: NODE_VERSION=$(node --version | sed 's/v//' | cut -d. -f1)
L46: log_error "Node.js >= 18 required. Found: $(node --version)"
L49: log_info "Node.js version: $(node --version)"
L133: echo "--- Management Server (most common) ---"
L163: echo "--- Reputation Service (threat intelligence) ---"
L168: echo "--- Harmony SASE (optional) ---"
L347: echo "  Usage:"
```

## scripts/integrations/chrome-devtools-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--browserUrl`, `--channel`, `--executablePath`, `--headless`, `--help`, `--path`, `--remote-debugging-port`, `--user-data-dir`, `--version`

```text
L13: #      explicit --executablePath, then reload the MCP runtime.
L15: # Why --executablePath instead of --channel: chrome-devtools-mcp's --channel
L19: # post-implementation notes). Pinning --executablePath to a NetClaw-managed,
L42: # (see: npx chrome-devtools-mcp@latest --help). NetClaw does not override
L63: node_major="$(node --version | sed -E 's/^v([0-9]+).*/\1/')"
L65: log_error "Node.js 18+ is required. Found: $(node --version)"
L68: log_info "Node.js version: $(node --version)"
L108: install_output="$(npx -y @puppeteer/browsers install chrome@stable --path "$BROWSER_CACHE_DIR" 2>&1 | tail -1)"
L114: log_warn "chrome-devtools-mcp may still auto-download its own copy on first use, but this is unverified — pass --executablePath manually if it fails."
L123: HEADLESS_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=true\",\"--executablePath=$EXECUTABLE_PATH\"]"
L124: VISIBLE_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=false\",\"--executablePath=$EXECUTABLE_PATH\"]"
L126: HEADLESS_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=true\"]"
L127: VISIBLE_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=false\"]"
L148: log_info "Use this --executablePath: $EXECUTABLE_PATH"
L165: echo "    npx chrome-devtools-mcp@latest --headless=false${EXECUTABLE_PATH:+ --executablePath=\"$EXECUTABLE_PATH\"}"
L172: echo "       google-chrome --remote-debugging-port=9222 --user-data-dir=/tmp/chrome-devtools-signin-profile"
L177: echo "       npx chrome-devtools-mcp@latest --browserUrl=http://127.0.0.1:9222"
```

## scripts/integrations/cisco-iq-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--key-stdin`

```text
L4: # Run with -h for usage. The API key is read from stdin (--key-stdin) or a hidden
```

## scripts/cisco_iq.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dry-run`, `--endpoint-override`, `--home`, `--json`, `--key-stdin`, `--live`, `--policy`, `--purge-credential`, `--region`, `--tools-file`

```text
L551: argparse.ArgumentParser(add_help=False)
L552: common.add_argument("--home", help="runtime home (default ~/.openclaw)")
L553: common.add_argument("--dry-run", action="store_true", help="preview only; write nothing")
L554: common.add_argument("--json", action="store_true")
L555: argparse.ArgumentParser(prog="cisco-iq-enable.sh", description=__doc__.splitlines()[0])
L556: p.add_subparsers(dest="cmd", required=True)
L557: sub.add_parser("enable", parents=[common])
L557: s.add_argument("--region")
L557: s.add_argument("--key-stdin", action="store_true")
L558: sub.add_parser("update", parents=[common])
L558: s.add_argument("--region")
L559: sub.add_parser("rotate", parents=[common])
L559: s.add_argument("--key-stdin", action="store_true")
L560: sub.add_parser("disable", parents=[common])
L560: s.add_argument("--purge-credential", action="store_true")
L561: sub.add_parser("status", parents=[common])
L562: sub.add_parser("diagnose", parents=[common])
L562: s.add_argument("--live", action="store_true")
L562: s.add_argument("--endpoint-override", help="loopback http(s) URL for tests")
L563: sub.add_parser("policy-check", parents=[common])
L563: s.add_argument("--tools-file")
L563: s.add_argument("--live", action="store_true")
L563: s.add_argument("--policy")
L563: s.add_argument("--endpoint-override")
L568: argv = sys.argv[1:] if argv is None else argv
```

## scripts/claw-control.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/cloudflared-transport.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--help`, `--lines`, `--no-pager`, `--now`, `--port`, `--property`, `--user`, `--version`

```text
L4: # Generates and manages a systemd --user unit for cloudflared tunnel transport.
L34: # Usage:
L35: #   ./scripts/cloudflared-transport.sh generate <tunnel-name> [--port PORT]
L39: #   ./scripts/cloudflared-transport.sh --help
L62: Usage:
L63: ${SCRIPT_NAME} generate <tunnel-name> [--port PORT]
L67: ${SCRIPT_NAME} --help | -h
L71: enable    Enable and start the unit (daemon-reload + enable --now)
L76: --port PORT   Local eN2N listener port (default: ${DEFAULT_PORT})
L77: --help, -h    Show this help
L80: # One-time setup for a tunnel named "netclaw-byrnbaker":
L89: ${SCRIPT_NAME} generate netclaw-byrnbaker --port 8443
L126: # Check that systemctl --user is functional
L129: systemctl --user show-environment >/dev/null 2>&1 || die "systemctl --user is not functional. Ensure XDG_RUNTIME_DIR is set and a user session is active (loginctl enable-linger \$USER)."
L226: echo "  systemctl --user daemon-reload"
L227: echo "  systemctl --user enable --now ${unit}"
L244: systemctl --user daemon-reload
L245: systemctl --user enable --now "${unit}"
L249: systemctl --user status "${unit}" --no-pager --lines=5 2>/dev/null || true
L251: info "Logs: journalctl --user -u ${unit} -f"
L263: state=$(systemctl --user is-active "${unit}" 2>/dev/null) || true
L270: systemctl --user show "${unit}" --property=MainPID,ActiveEnterTimestamp --no-pager 2>/dev/null | sed 's/^/  /'
L274: journalctl --user -u "${unit}" --no-pager --lines=10 2>/dev/null || true
L297: systemctl --user disable --now "${unit}" 2>/dev/null || true
L298: systemctl --user daemon-reload
L308: # Handle --help / -h / no args
L309: if [[ $# -eq 0 ]] || [[ "$1" == "--help" ]] || [[ "$1" == "-h" ]]; then
L316: case "${cmd}" in
L317: generate|enable|status|disable)
L319: --version|-V)
L323: *)
L324: die "Unknown subcommand '${cmd}'. Use '${SCRIPT_NAME} --help' for usage."
L330: die "Missing <tunnel-name>. Usage: ${SCRIPT_NAME} ${cmd} <tunnel-name>"
L336: # Parse optional flags (only --port is supported, only for generate)
L339: case "$1" in
L340: --port)
L342: die "--port requires a value"
L347: *)
L348: die "Unknown option '$1'. Use '${SCRIPT_NAME} --help' for usage."
L354: case "${cmd}" in
L355: generate) cmd_generate "${tunnel_name}" "${local_port}" ;;
L356: enable)   cmd_enable "${tunnel_name}" ;;
L357: status)   cmd_status "${tunnel_name}" ;;
L358: disable)  cmd_disable "${tunnel_name}" ;;
```

## scripts/component-launch.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--add`, `--server`

```text
L133: argparse.ArgumentParser(description=__doc__)
L134: parser.add_argument('component', choices=sorted(CONTRACT))
L135: parser.add_argument('--server')
```

## scripts/configure-netconverter.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--account`, `--env`, `--executable`, `--home`, `--interactive`, `--mode`, `--workspace`

```text
L47: argparse.ArgumentParser(description=__doc__)
L48: parser.add_argument('--env',required=True,type=Path)
L48: parser.add_argument('--home',required=True,type=Path)
L49: parser.add_argument('--interactive',action='store_true')
L49: parser.add_argument('--mode',choices=['hosted-readonly','local-terminal'])
L50: parser.add_argument('--account')
L50: parser.add_argument('--workspace')
L50: parser.add_argument('--executable')
```

## scripts/configure-testbed.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--env`, `--list-sources`, `--mode`, `--show-mode`, `--show-path`, `--sources`, `--static-path`, `--validate`

```text
L38: argparse.ArgumentParser(description=__doc__)
L39: parser.add_argument('--env',type=Path)
L40: parser.add_argument('--mode',choices=['static','dynamic'])
L41: parser.add_argument('--sources',default='')
L42: parser.add_argument('--static-path')
L43: parser.add_argument('--list-sources',action='store_true')
L44: parser.add_argument('--show-mode',action='store_true')
L45: parser.add_argument('--show-path',action='store_true')
L46: parser.add_argument('--validate',action='store_true')
```

## scripts/integrations/defenseclaw-disable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L5: # Usage: ./scripts/integrations/defenseclaw-disable.sh
```

## scripts/integrations/defenseclaw-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--args`, `--base-provider-type`, `--command`, `--connector`, `--detection-strategy`, `--domain`, `--env-key`, `--mode`, `--name`, `--no-restart`, `--non-interactive`, `--profile-id`, `--proto`, `--scanner-mode`, `--skip-scan`, `--tlsv1`, `--url`, `--user`, `--version`, `--yes`

```text
L6: # Usage: ./scripts/integrations/defenseclaw-enable.sh
L87: curl -fsSL --proto '=https' --tlsv1.2 -o "$2" "$1"
L108: case "$GUARDRAIL_MODE" in
L109: observe|action) ;;
L110: *) log_error "DEFENSECLAW_GUARDRAIL_MODE must be observe or action (got: $GUARDRAIL_MODE)."
L139: NODE_VER=$(node --version | sed 's/^v//' | cut -d. -f1)
L143: log_warn "Node.js 20+ recommended. Found: $(node --version)"
L182: case "$TOKEN_STATE" in
L183: secretref)
L193: absent)
L196: unreadable)
L200: *)
L275: # --connector openclaw wires the OpenClaw plugin. The installer keeps an
L277: if ! bash "$WORK_DIR/install.sh" --yes --connector openclaw; then
L286: CURRENT_VERSION=$(defenseclaw --version 2>/dev/null || echo "unknown")
L305: log_info "DefenseClaw: $(defenseclaw --version 2>/dev/null || echo unknown)"
L315: if ! defenseclaw init --connector openclaw --non-interactive --yes --scanner-mode local; then
L324: # traffic through the guardrail proxy on 127.0.0.1:4000. --no-restart: the operator
L326: if ! defenseclaw setup guardrail --connector openclaw --mode "$GUARDRAIL_MODE" \
L327: --scanner-mode local --detection-strategy regex_only --non-interactive --no-restart; then
L379: log_info "OpenShell already installed: $(openshell --version 2>/dev/null || echo unknown)"
L383: log_warn "  curl -fsSL --proto '=https' --tlsv1.2 -o openshell-install.sh $OPENSHELL_URL"
L423: cmd = ["defenseclaw", "mcp", "set", name, "--skip-scan"]
L425: cmd += ["--command", server["command"]]
L428: cmd += ["--args", json.dumps(args) if isinstance(args, list) else str(args)]
L430: cmd += ["--url", url]
L456: && command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
L495: echo "  ----------"
L505: defenseclaw setup provider add --name ollama-cloud --domain ollama.com \
L506: --env-key OLLAMA_API_KEY --profile-id ollama-cloud:default --base-provider-type ollama
L507: systemctl --user restart defenseclaw-sidecar   # if live reload reports the sidecar unreachable
L528: echo "       defenseclaw setup guardrail --connector openclaw --mode action \\"
L529: echo "         --scanner-mode local --detection-strategy regex_only --non-interactive --no-restart"
```

## scripts/integrations/defenseclaw-slack-guard.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--user`

```text
L21: # visible in `journalctl --user -u openclaw-gateway | grep slack-guard`.
```

## scripts/integrations/defenseclaw-slack-watch.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/deploy-skills.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--backups`, `--destination`, `--preview`, `--restore`, `--source`, `--state-base`

```text
L115: argparse.ArgumentParser(description=__doc__)
L116: parser.add_argument('--source', type=Path)
L117: parser.add_argument('--destination', type=Path)
L118: parser.add_argument('--backups', type=Path)
L119: parser.add_argument('--state-base', default='.openclaw')
L120: parser.add_argument('--restore', type=Path)
L121: parser.add_argument('--preview', action='store_true')
```

## scripts/integrations/dot-nginx-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L2: # Add the /netclaw-dot/ location to the zoom vhost. Run with sudo. Backs up, validates, rolls back on failure.
```

## scripts/edge-enrollments.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dry-run`, `--force`, `--older-than`, `--retire`, `--retire-stale`

```text
L151: argparse.ArgumentParser(
        description="List and retire NetClaw Mobile edge enrollments (FR-017).")
L153: ap.add_argument("--retire", metavar="MEMBER_ID",
                    help="retire this enrollment")
L155: ap.add_argument("--retire-stale", action="store_true",
                    help="retire every enrollment unseen beyond --older-than")
L157: ap.add_argument("--older-than", type=float, default=DEFAULT_STALE_DAYS,
                    metavar="DAYS",
                    help=f"staleness threshold in days (default {DEFAULT_STALE_DAYS})")
L160: ap.add_argument("--dry-run", action="store_true",
                    help="show what would be retired without doing it")
L162: ap.add_argument("--force", action="store_true",
                    help="retire a non-stale enrollment anyway (NOT reversible: "
                         "the pinned key is deleted and the device must re-enroll)")
L226: f"days. Retire with:  {os.path.basename(sys.argv[0])} --retire-stale")
```

## scripts/edge-heartbeat.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--dry-run`, `--member`, `--no-pager`, `--since`, `--stale-after-days`, `--user`

```text
L210: argparse.ArgumentParser()
L211: ap.add_argument("--dry-run", action="store_true",
                    help="print the heartbeat instead of pushing it")
L213: ap.add_argument("--member", help="push to only this member_id")
L214: ap.add_argument("--stale-after-days", type=float, default=3.0,
                    help="skip unreachable devices unseen for longer than this "
                         "(abandoned enrollments); ignored for --member")
L217: ap.add_argument("--all", action="store_true",
                    help="push to every enrolled device, including stale ones")
```

## scripts/enterprise-setup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow`, `--answers`, `--border-home`, `--ca-file`, `--client-id`, `--config`, `--days`, `--display-name`, `--dist`, `--help`, `--home`, `--id`, `--input-type`, `--issuer`, `--jit`, `--key-id`, `--kind`, `--label`, `--multi-user`, `--name`, `--no-jit`, `--origin`, `--password-file`, `--port`, `--private-key-file`, `--risk-name`, `--role`, `--secret-file`, `--secret-stdin`, `--team-id`, `--tenant`

```text
L448: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L449: parser.add_subparsers(dest='command', required=True)
L450: sub.add_parser('provision-border')
L451: cmd.add_argument('--home', required=True)
L452: cmd.add_argument('--origin', required=True)
L453: cmd.add_argument('--risk-name', default='netclaw')
L454: sub.add_parser('steps')
L455: cmd.add_argument('--kind', required=True, choices=KINDS)
L456: cmd.add_argument('--origin', required=True)
L457: cmd.add_argument('--id', required=True)
L458: sub.add_parser('add-provider')
L459: cmd.add_argument('--home', required=True)
L460: cmd.add_argument('--kind', required=True, choices=KINDS)
L461: cmd.add_argument('--id', required=True)
L462: cmd.add_argument('--label', required=True)
L463: cmd.add_argument('--client-id', required=True)
L464: cmd.add_argument('--issuer')
L465: cmd.add_argument('--tenant')
L466: cmd.add_argument('--allow', help='JSON object, for example {"groups":["netclaw-users"]}')
L467: cmd.add_argument('--jit', dest='jit', action='store_true', default=None)
L468: cmd.add_argument('--no-jit', dest='jit', action='store_false')
L469: cmd.add_argument('--secret-stdin', action='store_true')
L470: cmd.add_argument('--secret-file')
L471: cmd.add_argument('--private-key-file')
L472: cmd.add_argument('--key-id')
L473: cmd.add_argument('--team-id')
L474: cmd.add_argument('--ca-file')
L475: sub.add_parser('hud-config')
L476: cmd.add_argument('--home', required=True)
L477: cmd.add_argument('--dist')
L478: cmd.add_argument('--port', type=int, default=48207)
L479: sub.add_parser('summary').add_argument('--home', required=True)
L480: sub.add_parser('start-border').add_argument('--home', required=True)
L481: sub.add_parser('run').add_argument('--answers', required=True)
L479: sub.add_parser('summary')
L480: sub.add_parser('start-border')
L481: sub.add_parser('run')
```

## scripts/equinix-stdio.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--transport`

```text
```

## scripts/federation-control.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L102: action=sys.argv[1] if len(sys.argv)>1 else 'status'
```

## scripts/integrations/forward-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--get`

```text
L28: python3 "$NETCLAW_DIR/scripts/write-env.py" --get "$OPENCLAW_ENV" "$1"
L52: case "$forward_url" in
L54: *) log_error "Forward base URL must start with https:// (the API token is sent as HTTP Basic); not stored." ;;
```

## scripts/integrations/forward-mcp-check.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/gait-stdio.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L34: os.execv(venv_python, [venv_python, os.path.abspath(__file__), *sys.argv[1:]])
```

## scripts/gait-venv-setup.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--restore`

```text
L2: # Create a verified isolated GAIT generation; retain prior runtime for --restore.
```

## scripts/genie-worlds/approved-projection.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/audit.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/campaign-budget.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/check-runtime.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/cli.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L8: const [command, ...args] = process.argv.slice(2);
L45: "Usage: node cli.mjs serve | live-serve <packet> | evidence-serve | status <operation-id> | evidence <operation-id> | stop <operation-id>",
```

## scripts/genie-worlds/collection_request.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--capability`, `--capability-sha256`, `--request-id`, `--state-root`

```text
L309: argparse.ArgumentParser(description=__doc__)
L310: parser.add_argument('action', choices=('collect', 'status'))
L311: parser.add_argument('--state-root', required=True)
L312: parser.add_argument('--request-id', required=True)
L313: parser.add_argument('--capability')
L314: parser.add_argument('--capability-sha256')
```

## scripts/genie-worlds/collector.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--child`

```text
L252: if __name__ == '__main__' and len(sys.argv) == 3 and sys.argv[1] == '--child':
L253: _child(sys.argv[2])
```

## scripts/genie-worlds/facts.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/genie-worlds/fixture-provider.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L42: ...(this.noUsage ? {} : { usage: { video_output_tokens: 0 } }),
```

## scripts/genie-worlds/ledger.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/live-packet.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/manager.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L66: reported_usage: terminal_receipt?.usage || null,
```

## scripts/genie-worlds/mcp_server.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/genie-worlds/model.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/native_adapter.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/genie-worlds/native_connection.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/genie-worlds/native_read.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/genie-worlds/native_session.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/genie-worlds/offline-snapshot.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/package.json

All package.json script commands. Arguments after -- are delegated to the underlying command.

Flags mentioned: `--test`

```text
L1: npm run test → node --test ../../tests/genie-worlds/*.test.mjs
L1: npm run start → node cli.mjs serve
```

## scripts/genie-worlds/preparation.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/provider.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/ralph-runner.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check`, `--color`, `--ephemeral`, `--json`, `--output-last-message`, `--output-schema`, `--show-current`

```text
L210: argparse.ArgumentParser()
L211: parser.add_argument('--check', action='store_true')
```

## scripts/genie-worlds/viewer/network-graph.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/viewer/selection.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/viewer/viewer.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/worker.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L360: if (process.argv[1] === fileURLToPath(import.meta.url)) {
L361: const [root, id, provider, packetPath] = process.argv.slice(2);
```

## scripts/genie-worlds/world-designs.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/genie-worlds/world-suite-runner.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check`, `--color`, `--ephemeral`, `--json`, `--next`, `--output-last-message`, `--output-schema`, `--run`, `--show-current`

```text
L135: argparse.ArgumentParser()
L136: group.add_argument('--check',action='store_true')
L136: group.add_argument('--next',action='store_true')
L137: group.add_argument('--run',action='store_true',help='Continue sequentially up to 50 passes, stopping for review/failure/owner stop')
```

## scripts/ha-cloud/godaddy-ddns.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--max-time`

```text
L16: #   DDNS_NAME     required   record name, e.g. netclaw  ("@" for the apex)
L36: ip="$(curl -fsS --max-time 10 "$url" 2>/dev/null | tr -d '[:space:]')"
L45: curl -fsS --max-time 15 \
L65: code="$(curl -fsS --max-time 20 -o /dev/null -w '%{http_code}' \
L70: case "$code" in
L71: 2*) log "updated ${DDNS_NAME}.${DDNS_DOMAIN} -> ${wanted} (ttl ${TTL})" ;;
L72: *)  log "ERROR GoDaddy PUT returned HTTP ${code}"; exit 1 ;;
```

## scripts/ha-cloud/ha-cloud-azure.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--access`, `--address-prefixes`, `--admin-username`, `--allocation-method`, `--allow-vnet-access`, `--authentication-type`, `--destination-port-ranges`, `--image`, `--location`, `--name`, `--no-wait`, `--nsg`, `--nsg-name`, `--os-disk-size-gb`, `--output`, `--priority`, `--protocol`, `--public-ip-address`, `--query`, `--remote-vnet`, `--size`, `--sku`, `--source-address-prefixes`, `--ssh-key-values`, `--storage-sku`, `--subnet`, `--subnet-name`, `--subnet-prefixes`, `--tag`, `--tags`, `--vnet-name`, `--yes`

```text
L1: # Azure driver for ha-cloud.sh (sourced). One resource group per phase; everything tagged netclaw-spec=198 phase=<id>.
L13: az_region() { case "$1" in nne1) echo "${R10_AZ_REGION_NNE1:-canadacentral}";; ew1) echo "${R10_AZ_REGION_EW1:-westeurope}";; ase1) echo "${R10_AZ_REGION_ASE1:-southeastasia}";; *) echo "unknown code $1" >&2; return 2;; esac; }
L14: az_cidr() { case "$1" in nne1) echo 10.198.1.0/24;; ew1) echo 10.198.2.0/24;; ase1) echo 10.198.3.0/24;; *) return 2;; esac; }
L25: if [ "$HA_DRY" = 1 ] || [ "$(az group exists --name "$rg")" = "false" ]; then
L26: run az group create --name "$rg" --location "$region" --tags $(az_tags "$phase") --output none
L28: run az network vnet create -g "$rg" -n "vnet-$vm" -l "$region" --address-prefixes "$cidr" --subnet-name default --subnet-prefixes "$cidr" --tags $(az_tags "$phase") --output none
L29: run az network nsg create -g "$rg" -n "nsg-$vm" -l "$region" --tags $(az_tags "$phase") --output none
L30: run az network nsg rule create -g "$rg" --nsg-name "nsg-$vm" -n ssh-owner --priority 100 --access Allow --protocol Tcp --destination-port-ranges 22 --source-address-prefixes "$ssh" --output none
L31: run az network nsg rule create -g "$rg" --nsg-name "nsg-$vm" -n https-owner --priority 110 --access Allow --protocol Tcp --destination-port-ranges 443 --source-address-prefixes "$https" --output none
L34: run az network nsg rule create -g "$rg" --nsg-name "nsg-$vm" -n in2n --priority 120 --access Allow --protocol Tcp --destination-port-ranges 7444 7443 --source-address-prefixes "$ssh" --output none
L35: run az network public-ip create -g "$rg" -n "pip-$vm" -l "$region" --sku Standard --allocation-method Static --tags $(az_tags "$phase") --output none
L36: run az vm create -g "$rg" -n "$vm" -l "$region" --size "$size" --image "$AZ_IMAGE" --admin-username "$AZ_SSH_USER" \
L37: --ssh-key-values "${AZ_SSH_KEY}.pub" --authentication-type ssh --vnet-name "vnet-$vm" --subnet default --nsg "nsg-$vm" --public-ip-address "pip-$vm" \
L38: --os-disk-size-gb "${R10_OS_DISK_GB:-40}" --storage-sku StandardSSD_LRS --tags $(az_tags "$phase") --output none
L41: cloud_ip() { run az network public-ip show -g "$(az_rg "$1")" -n "pip-$(az_vm "$1" "$2")" --query ipAddress -o tsv; }
L59: if [ "$HA_DRY" = 1 ]; then remote="<resource-id:$vb>"; else remote="$(az network vnet show -g "$rg" -n "$vb" --query id -o tsv)"; fi
L60: run az network vnet peering create -g "$rg" -n "$va-to-$vb" --vnet-name "$va" --remote-vnet "$remote" --allow-vnet-access --output none
L63: cloud_stop() { run az vm deallocate -g "$(az_rg "$1")" -n "$(az_vm "$1" "$2")" --output none; }
L64: cloud_start() { run az vm start -g "$(az_rg "$1")" -n "$(az_vm "$1" "$2")" --output none; }
L67: run az group delete --name "$rg" --yes --no-wait
L68: [ "$HA_DRY" = 1 ] && { echo "poll: az group exists -n $rg ; az resource list --tag netclaw-spec=198 -o table"; return; }
L69: for _ in $(seq 1 60); do [ "$(az group exists --name "$rg")" = "false" ] && break; sleep 10; done
L70: [ "$(az group exists --name "$rg")" = "false" ] || { echo "group $rg still exists" >&2; return 1; }
L73: cloud_list() { run az resource list --tag netclaw-spec=198 --query "[${1:+?tags.phase=='$1'}].{name:name,type:type,loc:location,phase:tags.phase}" -o table; }
```

## scripts/ha-cloud/ha-cloud-gcp.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow`, `--boot-disk-size`, `--command`, `--description`, `--direction`, `--filter`, `--format`, `--gcp-firewall`, `--image-family`, `--image-project`, `--labels`, `--machine-type`, `--network`, `--project`, `--quiet`, `--source-ranges`, `--source-tags`, `--tags`, `--target-tags`, `--tunnel-through-iap`, `--zone`

```text
L7: gcp_zone() { case "$1" in nne1) echo northamerica-northeast1-b;; ew1) echo europe-west1-b;; ase1) echo asia-southeast1-a;; gcpm) echo us-central1-a;; *) echo "unknown code $1" >&2; return 2;; esac; }
L11: run gcloud compute instances create "$(gcp_vm "$code")" --zone="$(gcp_zone "$code")" --project="$GCP_PROJECT" --machine-type="$size" \
L12: --image-family="$GCP_IMAGE_FAMILY" --image-project="$GCP_IMAGE_PROJECT" --boot-disk-size="${R10_OS_DISK_GB:-40}GB" \
L13: --tags="nc198-$phase" --labels="$(gcp_labels "$phase")" --quiet
L16: run gcloud compute ssh "$(gcp_vm "$2")" --zone="$(gcp_zone "$2")" --project="$GCP_PROJECT" --tunnel-through-iap --quiet --command="$3" -- -o StrictHostKeyChecking=no -o ServerAliveInterval=20
L20: run gcloud compute scp "$@" "$(gcp_vm "$code"):/tmp/" --zone="$(gcp_zone "$code")" --project="$GCP_PROJECT" --tunnel-through-iap --quiet
L22: cloud_ip() { run gcloud compute instances describe "$(gcp_vm "$2")" --zone="$(gcp_zone "$2")" --project="$GCP_PROJECT" --format='value(networkInterfaces[0].accessConfigs[0].natIP)'; }
L24: # Rules are scoped to the target tag nc198-<phase>, named nc198-<phase>-*, and listed in the watchdog manifest (--gcp-firewall).
L27: run gcloud compute firewall-rules create "nc198-$phase-owner" --network="$net" --project="$GCP_PROJECT" --direction=INGRESS \
L28: --allow=tcp:443,tcp:7443,tcp:7444 --source-ranges="$owner" --target-tags="nc198-$phase" --description="netclaw-spec=198 run-id=${R10_RUN_ID:-}" --quiet
L29: run gcloud compute firewall-rules create "nc198-$phase-mesh" --network="$net" --project="$GCP_PROJECT" --direction=INGRESS \
L30: --allow=tcp:12379,tcp:12380,tcp:7443,tcp:7444 --source-tags="nc198-$phase" --target-tags="nc198-$phase" --description="netclaw-spec=198 run-id=${R10_RUN_ID:-}" --quiet
L33: cloud_stop() { run gcloud compute instances stop "$(gcp_vm "$2")" --zone="$(gcp_zone "$2")" --project="$GCP_PROJECT" --quiet; }
L34: cloud_start() { run gcloud compute instances start "$(gcp_vm "$2")" --zone="$(gcp_zone "$2")" --project="$GCP_PROJECT" --quiet; }
L37: if [ "$HA_DRY" = 1 ]; then echo "gcloud compute instances list --filter labels.netclaw-spec=198 AND labels.phase=$phase | delete each"; return; fi
L38: gcloud compute instances list --project="$GCP_PROJECT" --filter="labels.netclaw-spec=198 AND labels.phase=$phase" --format='value(name,zone.basename())' |
L39: while read -r n z; do [ -n "$n" ] && gcloud compute instances delete "$n" --zone="$z" --project="$GCP_PROJECT" --quiet; done
L41: gcloud compute firewall-rules describe "$r" --project="$GCP_PROJECT" >/dev/null 2>&1 &&
L42: gcloud compute firewall-rules delete "$r" --project="$GCP_PROJECT" --quiet || true
L45: cloud_list() { run gcloud compute instances list --project="$GCP_PROJECT" --filter="labels.netclaw-spec=198${1:+ AND labels.phase=$1}" --format='table(name,zone.basename(),status,labels.phase)'; }
L49: run gcloud compute scp "${srcs[@]}" "$dir/" --zone="$(gcp_zone "$code")" --project="$GCP_PROJECT" --tunnel-through-iap --quiet
```

## scripts/ha-cloud/ha-cloud.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dry-run`

```text
L2: # Spec 198 cloud driver: ha-cloud.sh <gcp|azure> <verb> [--dry-run] [args...]
L4: # --dry-run prints every provider command and executes nothing. No verb prints a secret.
L8: [ -n "$provider" ] && [ -n "$verb" ] || { echo "usage: ha-cloud.sh <gcp|azure> <verb> [--dry-run] [args]" >&2; exit 2; }
L11: for a in "$@"; do if [ "$a" = "--dry-run" ]; then HA_DRY=1; else args+=("$a"); fi; done
```

## scripts/ha-cloud/ha-cluster.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--acquire-authority`, `--action`, `--admin-config-file`, `--admin-config-sha256`, `--change-id`, `--config-file`, `--config-sha256`, `--host-certificate-file`, `--host-key-id`, `--node-id`, `--old-manifest-file`, `--out`, `--receipt-file`, `--role`, `--snapshot-file`, `--state-dir`, `--target`

```text
L34: argparse.ArgumentParser(description=__doc__)
L35: p.add_argument('command', choices=['setup', 'status', 'export', 'drain', 'retire', 'resume',
        'voter-prepare', 'voter-apply', 'voter-reconcile', 'restore-install', 'restore-activate'])
L37: p.add_argument('--config-file', required=True)
L38: p.add_argument('--config-sha256', required=True)
L39: p.add_argument('--role', choices=['border', 'member'], default='border')
L40: p.add_argument('--state-dir')
L41: p.add_argument('--node-id')
L42: p.add_argument('--acquire-authority', action='store_true', help='Explicit maintenance campaign; a busy authority is refused')
L43: p.add_argument('--out')
L44: p.add_argument('--admin-config-file', help='Separate private operator etcd administrator config; never a member credential')
L45: p.add_argument('--admin-config-sha256')
L46: p.add_argument('--action', choices=['add_learner', 'remove', 'promote'])
L47: p.add_argument('--target')
L48: p.add_argument('--change-id')
L49: p.add_argument('--old-manifest-file')
L50: p.add_argument('--snapshot-file')
L51: p.add_argument('--receipt-file')
L52: p.add_argument('--host-certificate-file')
L53: p.add_argument('--host-key-id')
```

## scripts/ha-cloud/ha-cost-estimate.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--fail-above`

```text
L43: argparse.ArgumentParser(description=__doc__)
L44: ap.add_argument("--fail-above", type=float, default=None)
```

## scripts/ha-cloud/ha-dns-godaddy.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--id6`, `--ip`

```text
L121: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L122: ap.add_argument("cmd", choices=("plan", "apply"), nargs="?", default="plan")
L123: ap.add_argument("--id6", action="append", help="code=hex6, e.g. nne1=3fa9c2 (repeat for all 3)")
L124: ap.add_argument("--ip", action="append", help="code=ipv4 (repeat for all 3)")
L125: ap.add_argument("--apply", action="store_true", help="required for apply (DNS writes)")
L148: if args.cmd == "plan" or not args.apply:
L149: out("plan only (GET); no DNS written." + ("" if args.cmd == "plan" else " apply needs --apply."))
L150: return 0 if args.cmd == "plan" else 2
```

## scripts/ha-cloud/ha-gcp-multiregion.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--address`, `--allow`, `--boot-disk-size`, `--boot-disk-type`, `--confirm-cost`, `--confirm-list-sha256`, `--delete`, `--direction`, `--filter`, `--format`, `--image-family`, `--image-project`, `--labels`, `--list`, `--machine-type`, `--metadata`, `--network`, `--project`, `--quiet`, `--range`, `--region`, `--source-ranges`, `--subnet`, `--subnet-mode`, `--tags`, `--target-tags`, `--zone`

```text
L226: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L227: ap.add_subparsers(dest="cmd", required=True)
L228: sub.add_parser("plan")
L229: sub.add_parser("apply")
L229: a.add_argument("--confirm-cost", action="store_true")
L230: sub.add_parser("status")
L231: sub.add_parser("teardown")
L231: t.add_argument("--list", action="store_true", dest="list_only")
L232: t.add_argument("--delete", action="store_true")
L232: t.add_argument("--confirm-list-sha256", default="")
L234: if args.cmd == "plan":
L236: if args.cmd == "apply":
L238: if args.cmd == "status":
```

## scripts/ha-cloud/ha-r09-deploy-gen.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cert`, `--command`, `--hud-tar`, `--key`, `--no-pager`, `--project`, `--quiet`, `--tunnel-through-iap`, `--zone`

```text
L9: zone() { case "$1" in nne1) echo northamerica-northeast1-b;; ew1) echo europe-west1-b;; ase1) echo asia-southeast1-a;; esac; }
L11: ssh_() { gcloud compute ssh "nc182-border-$1" --zone="$(zone "$1")" --project=netclaw-506315 --tunnel-through-iap --quiet --command="$2" -- -o StrictHostKeyChecking=no -o ServerAliveInterval=20 2>&1 | grep -v "iap\|NumPy\|^$\|WARNING"; return "${PIPESTATUS[0]}"; }
L12: scp_() { local c="$1"; shift; gcloud compute scp "$@" "nc182-border-$c:/tmp/" --zone="$(zone "$c")" --project=netclaw-506315 --tunnel-through-iap --quiet >/dev/null 2>&1; }
L17: retry ssh_ "$c" "sudo systemctl stop nc182-hud nc182-border 2>/dev/null; sudo journalctl -u nc182-border --no-pager > /tmp/border-$c.log 2>/dev/null; sudo tar czf /tmp/prev-$c.tgz -C /var/lib nc182 2>/dev/null; sudo chmod 644 /tmp/prev-$c.tgz /tmp/border-$c.log" >/dev/null
L18: retry gcloud compute scp "nc182-border-$c:/tmp/prev-$c.tgz" "nc182-border-$c:/tmp/border-$c.log" "$EV/" --zone="$(zone "$c")" --project=netclaw-506315 --tunnel-through-iap --quiet >/dev/null 2>&1
L35: retry ssh_ "$c" "sudo /opt/nc182/venv/bin/python -B /tmp/r09_vm_hud.py --hud-tar /tmp/hud-source.tar --cert /tmp/$d.crt --key /tmp/$d.key; sudo shred -u /tmp/$d.key /tmp/$d.crt; sudo bash /tmp/ha-r09-vm-units.sh hud; sleep 6; systemctl is-active nc182-hud" | grep -o 'prepare_exit": [0-9]*\|^active\|inactive\|failed' | tr '\n' ' ' | sed "s/^/$c hud: /"; echo
```

## scripts/ha-cloud/ha-r09-deploy-workspace.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cert`, `--command`, `--hud-tar`, `--installation-id`, `--key`, `--out`, `--out-dir`, `--project`, `--quiet`, `--tunnel-through-iap`, `--zone`

```text
L8: zone() { case "$1" in nne1) echo northamerica-northeast1-b;; ew1) echo europe-west1-b;; ase1) echo asia-southeast1-a;; esac; }
L10: ssh_() { gcloud compute ssh "nc182-border-$1" --zone="$(zone "$1")" --project=netclaw-506315 --tunnel-through-iap --quiet --command="$2" -- -o StrictHostKeyChecking=no -o ServerAliveInterval=20 2>&1 | grep -v "iap\|NumPy\|^$\|WARNING"; return "${PIPESTATUS[0]}"; }
L11: scp_() { local c="$1"; shift; gcloud compute scp "$@" "nc182-border-$c:/tmp/" --zone="$(zone "$c")" --project=netclaw-506315 --tunnel-through-iap --quiet >/dev/null 2>&1; }
L15: [ -f "$W/workspace-backend.tar" ] || $PY labs/ha/r09_workspace.py pack --out "$W/workspace-backend.tar"
L20: [ -f "$d/workspace.edge.json" ] || $PY labs/ha/r09_workspace.py render --installation-id "$(node_json "$c")" --out-dir "$d" >/dev/null
L26: echo "$c hud: $(retry ssh_ "$c" "sudo systemctl stop nc182-hud; sudo /opt/nc182/venv/bin/python -B /tmp/r09_vm_hud.py --hud-tar /tmp/hud-source.tar --cert /var/lib/nc182/tls/fullchain.pem --key /var/lib/nc182/tls/key.pem | grep -o 'prepare_exit\": [0-9]*'; sudo systemctl start nc182-hud; sleep 6; systemctl is-active nc182-hud nc182-wshud nc182-gateway" | tr '\n' ' ')"
```

## scripts/ha-cloud/ha-r09-place-provider-key.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--command`, `--project`, `--quiet`, `--tunnel-through-iap`, `--zone`

```text
L14: case "$code" in nne1) z=northamerica-northeast1-b;; ew1) z=europe-west1-b;; ase1) z=asia-southeast1-a;; *) exit 2;; esac
L16: python3 - "$envfile" <<'PY' | gcloud compute ssh "nc182-border-$code" --zone="$z" --project=netclaw-506315 --tunnel-through-iap --quiet \
L17: --command='sudo install -d -m 0750 /etc/nc182 && sudo sh -c "umask 077; cat > /etc/nc182/provider.env" && sudo chown root:root /etc/nc182/provider.env && sudo chmod 0600 /etc/nc182/provider.env && sudo test -s /etc/nc182/provider.env && echo placed' -- -o StrictHostKeyChecking=no
```

## scripts/ha-cloud/ha-r09-push.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--bundle`, `--command`, `--project`, `--quiet`, `--refreeze`, `--source-manifest-file`, `--source-manifest-sha256`, `--source-tar`, `--tunnel-through-iap`, `--zone`

```text
L6: case "$code" in nne1) z=northamerica-northeast1-b;; ew1) z=europe-west1-b;; ase1) z=asia-southeast1-a;; *) exit 2;; esac
L8: scp() { gcloud compute scp "$@" --zone="$z" --project=netclaw-506315 --tunnel-through-iap --quiet >/dev/null 2>&1; }
L9: ssh() { gcloud compute ssh "$vm" --zone="$z" --project=netclaw-506315 --tunnel-through-iap --quiet --command="$1" -- -o StrictHostKeyChecking=no -o ServerAliveInterval=20; }
L12: ssh "sudo mv /tmp/$code.tar /tmp/bundle.tar && sudo /opt/nc182/venv/bin/python -B /tmp/r09_vm_finalize.py --source-tar /tmp/source.tar --bundle /tmp/bundle.tar --source-manifest-sha256 $msha --source-manifest-file /tmp/source-manifest.json --refreeze && sudo cp /tmp/etcd-owned.json /tmp/cluster.json /var/lib/nc182/ && sudo chown nc182:nc182 /var/lib/nc182/etcd-owned.json /var/lib/nc182/cluster.json && sudo chmod 600 /var/lib/nc182/etcd-owned.json /var/lib/nc182/cluster.json"
```

## scripts/ha-cloud/ha-r09-vm-bootstrap.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--format`, `--home-dir`, `--no-same-owner`, `--now`, `--proto`, `--python`, `--shell`, `--strip-components`, `--system`, `--tlsv1`, `--version`

```text
L9: systemctl enable --now docker chrony >/dev/null 2>&1
L11: id nc182 >/dev/null 2>&1 || useradd --system --home-dir /var/lib/nc182 --shell /usr/sbin/nologin nc182
L15: sysctl --system >/dev/null
L24: curl -fsSL --proto '=https' --tlsv1.2 \
L28: tar -xzf "$uvdir/uv.tar.gz" -C /opt/nc182/uv --strip-components=1 --no-same-owner  # root-owned, not the archive uid
L32: /opt/nc182/uv/uv venv --python 3.12 /opt/nc182/venv >/dev/null
L33: /opt/nc182/uv/uv pip install --python /opt/nc182/venv/bin/python -q \
L45: mkdir -p /opt/nc182/node && tar -xJf /tmp/node.tar.xz -C /opt/nc182/node --strip-components=1 --no-same-owner
L51: docker image inspect gcr.io/etcd-development/etcd:v3.6.16 --format '{{index .RepoDigests 0}}' >/var/lib/nc182/etcd-image.digest
L53: echo "python: $(/opt/nc182/venv/bin/python --version) node: $(/opt/nc182/node/bin/node --version) docker: $(docker --version)"
```

## scripts/ha-cloud/ha-r09-vm-net-etcd.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--advertise-client-urls`, `--auto-compaction-mode`, `--auto-compaction-retention`, `--cap-drop`, `--cert-file`, `--client-cert-auth`, `--data-dir`, `--dport`, `--election-timeout`, `--filter`, `--format`, `--heartbeat-interval`, `--initial-advertise-peer-urls`, `--initial-cluster`, `--initial-cluster-state`, `--initial-cluster-token`, `--key-file`, `--label`, `--listen-client-urls`, `--listen-peer-urls`, `--log-level`, `--memory`, `--name`, `--network`, `--now`, `--peer-cert-file`, `--peer-client-cert-auth`, `--peer-key-file`, `--peer-trusted-ca-file`, `--quota-backend-bytes`, `--restart`, `--security-opt`, `--tls-min-version`, `--to-destination`, `--trusted-ca-file`, `--user`

```text
L19: ExecStart=/bin/sh -c 'ip addr show dev lo | grep -q "$public/32" || ip addr add $public/32 dev lo; iptables -t nat -C PREROUTING -d $internal -p tcp --dport $IN2N -j DNAT --to-destination $public:$IN2N 2>/dev/null || iptables -t nat -A PREROUTING -d $internal -p tcp --dport $IN2N -j DNAT --to-destination $public:$IN2N'
L23: systemctl daemon-reload; systemctl enable --now nc182-net.service >/dev/null 2>&1
L32: docker run -d --name nc182-etcd --restart unless-stopped --network host \
L33: --label netclaw.spec=182 --label netclaw.owner=$name \
L34: --user $uid:$gid --memory 1g --cap-drop ALL --security-opt no-new-privileges -e GOMEMLIMIT=768MiB \
L36: gcr.io/etcd-development/etcd:v3.6.16 /usr/local/bin/etcd --name v$idx --data-dir /data \
L37: --listen-client-urls https://$internal:2379,https://127.0.0.1:2379 --advertise-client-urls https://$internal:2379 \
L38: --listen-peer-urls https://$internal:2380 --initial-advertise-peer-urls https://$internal:2380 \
L39: --initial-cluster "$cluster" --initial-cluster-token $name --initial-cluster-state new \
L40: --cert-file /pki/server.crt --key-file /pki/server.key --trusted-ca-file /pki/client-ca.crt --client-cert-auth=true \
L41: --peer-cert-file /pki/peer.crt --peer-key-file /pki/peer.key --peer-trusted-ca-file /pki/peer-ca.crt --peer-client-cert-auth=true \
L42: --tls-min-version=TLS1.3 --heartbeat-interval $hb --election-timeout $el \
L43: --quota-backend-bytes 134217728 --auto-compaction-mode periodic --auto-compaction-retention 10m --log-level warn
L45: docker ps --filter name=nc182-etcd --format '{{.Names}} {{.Status}}'
```

## scripts/ha-cloud/ha-r09-vm-units.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--contract`, `--now`

```text
L14: ExecStart=/opt/nc182/venv/bin/python -I -B /opt/nc182/source/scripts/protected-role.py --contract $S/contract.json run
L35: case "${1:-}" in
L36: border) systemctl enable --now nc182-border.service ;;
L37: hud) systemctl enable --now nc182-hud.service ;;
```

## scripts/ha-cloud/ha-r09-vm-workspace.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dport`, `--home-dir`, `--ignore-scripts`, `--no-audit`, `--no-fund`, `--no-same-owner`, `--now`, `--omit`, `--port`, `--prefix`, `--shell`, `--system`, `--uid-owner`, `--version`

```text
L24: id "$WS_USER" >/dev/null 2>&1 || useradd --system --home-dir "$WS_STATE" --shell /usr/sbin/nologin "$WS_USER"
L31: npm install --prefix "$OC_PREFIX" --ignore-scripts --no-audit --no-fund "openclaw@$OPENCLAW_VERSION" >/dev/null
L38: tar -xf /tmp/workspace-backend.tar -C "$BACKEND_ROOT" --no-same-owner
L39: (cd "$BACKEND_ROOT/ui/netclaw-visual" && npm ci --omit=dev --ignore-scripts --no-audit --no-fund >/dev/null)
L51: ExecStart=/bin/sh -c 'iptables -C OUTPUT -d 169.254.169.254 -m owner --uid-owner $WS_USER -j REJECT 2>/dev/null || iptables -I OUTPUT -d 169.254.169.254 -m owner --uid-owner $WS_USER -j REJECT; for proto in udp tcp; do iptables -C OUTPUT -d 169.254.169.254 -p \$proto --dport 53 -m owner --uid-owner $WS_USER -j ACCEPT 2>/dev/null || iptables -I OUTPUT 1 -d 169.254.169.254 -p \$proto --dport 53 -m owner --uid-owner $WS_USER -j ACCEPT; done'
L55: systemctl daemon-reload; systemctl enable --now nc182-ws-fw.service >/dev/null 2>&1
L56: echo "install ok: openclaw $("$OC_PREFIX/node_modules/.bin/openclaw" --version 2>/dev/null | head -1)"
L102: ExecStart=$OC_PREFIX/node_modules/.bin/openclaw gateway --port $GATEWAY_PORT
L134: systemctl enable --now nc182-gateway.service; sleep 8
L135: systemctl enable --now nc182-wshud.service; sleep 8
L141: case "${1:-}" in
L142: install) install_all ;;
L143: configure) configure_all ;;
L144: start) start_all ;;
L145: *) echo "usage: $0 install|configure|start" >&2; exit 2 ;;
```

## scripts/ha-cloud/ha-r09a-deploy.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--address`, `--allow`, `--boot-disk-size`, `--boot-disk-type`, `--command`, `--confirm`, `--confirm-cost`, `--delete-disks`, `--filter`, `--format`, `--g1-file`, `--image-family`, `--image-project`, `--labels`, `--machine-type`, `--network`, `--project`, `--quiet`, `--range`, `--region`, `--source-ranges`, `--subnet`, `--subnet-mode`, `--tags`, `--target-tags`, `--tunnel-through-iap`, `--zone`

```text
L5: #   ha-r09a-deploy.sh apply --confirm-cost --g1-file FILE    create (refused without BOTH the flag and an approval file)
L6: #   ha-r09a-deploy.sh status                                 list owned resources (label netclaw-spec=183 / prefix nc183-)
L8: #   ha-r09a-deploy.sh teardown --confirm                     list, then delete ONLY owned resources
L10: # Ownership: label `netclaw-spec=183` or name prefix `nc183-`. The default network, default-* firewall rules and anything
L32: g() { "$GCLOUD" "$@" --project="$PROJECT" --quiet; }
L54: echo "Cost: see specs/185-openshell-defenseclaw-gcp/cost-model.md (apply requires --confirm-cost and --g1-file)."
L59: [ "$confirm" = 1 ] || die "refused: apply requires --confirm-cost (owner must confirm the line-item estimate first, gate G1)"
L60: [ -n "$file" ] || die "refused: apply requires --g1-file <approval file>"
L71: case "$1" in --confirm-cost) confirm=1 ;; --g1-file) shift; file="${1:-}" ;; *) die "unknown option $1" ;; esac; shift
L75: exists networks "$NETWORK" || g compute networks create "$NETWORK" --subnet-mode=custom >/dev/null
L76: exists "networks subnets" "$SUBNET" --region="$REGION" || g compute networks subnets create "$SUBNET" --network="$NETWORK" --region="$REGION" --range="$CIDR" >/dev/null
L77: exists firewall-rules "nc183-allow-iap-ssh" || g compute firewall-rules create nc183-allow-iap-ssh --network="$NETWORK" --allow=tcp:22 --source-ranges=35.235.240.0/20 --target-tags=nc183-node >/dev/null
L78: exists firewall-rules "nc183-allow-mesh" || g compute firewall-rules create nc183-allow-mesh --network="$NETWORK" --allow=tcp:2379-2380,tcp:12379,tcp:7443 --source-ranges="$CIDR" --target-tags=nc183-node >/dev/null
L79: exists firewall-rules "nc183-allow-public" || g compute firewall-rules create nc183-allow-public --network="$NETWORK" --allow=tcp:443,tcp:7444 --source-ranges=0.0.0.0/0 --target-tags=nc183-border >/dev/null
L81: exists addresses "nc183-ip-$ip" --region="$REGION" || g compute addresses create "nc183-ip-$ip" --region="$REGION" >/dev/null
L92: [ -n "$ip" ] && addr="--address=$ip"
L93: exists instances "$name" --zone="$zone" && { log "$name exists"; return 0; }
L95: g compute instances create "$name" --zone="$zone" --machine-type="$type" --subnet="$SUBNET" $addr \
L96: --tags="$tags" --labels="$LABELS,netclaw-role=$role" --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
L97: --boot-disk-size="${disk}GB" --boot-disk-type=pd-balanced >/dev/null
L101: echo "== instances";   g compute instances list --filter="labels.netclaw-spec=183" --format="table(name,zone.basename(),machineType.basename(),status,networkInterfaces[0].accessConfigs[0].natIP)" || true
L102: echo "== addresses";   g compute addresses list --filter="name~^nc183-" --format="table(name,region.basename(),address,status)" || true
L103: echo "== firewalls";   g compute firewall-rules list --filter="name~^nc183-" --format="table(name,network.basename(),sourceRanges.list():label=SRC)" || true
L104: echo "== network";     g compute networks list --filter="name~^nc183-" --format="table(name)" || true
L105: echo "== subnets";     g compute networks subnets list --filter="name~^nc183-" --format="table(name,region.basename(),ipCidrRange)" || true
L112: case "$name" in nc183-border-a) zone="$ZONE_A" ;; nc183-border-b) zone="$ZONE_B" ;; nc183-witness) zone="$ZONE_W" ;; *) die "unknown owned instance $name" ;; esac
L114: out="$("$GCLOUD" compute ssh "$name" --zone="$zone" --project="$PROJECT" --tunnel-through-iap --quiet --command="$command" -- -o StrictHostKeyChecking=no -o ServerAliveInterval=20 2>&1)" && { printf '%s\n' "$out"; return 0; }
L124: g compute "$@" list --format="value(name)" 2>/dev/null | grep -E "$OWNED_RE" || true
L129: while [ $# -gt 0 ]; do case "$1" in --confirm) confirm=1 ;; *) die "unknown option $1" ;; esac; shift; done
L131: inst="$(g compute instances list --filter="labels.netclaw-spec=183" --format='value(name,zone.basename())' 2>/dev/null | awk '$1 ~ /^nc183-/' || true)"
L133: addr="$(g compute addresses list --filter='name~^nc183-' --format='value(name,region.basename())' 2>/dev/null | awk '$1 ~ /^nc183-/' || true)"
L134: sub="$(g compute networks subnets list --filter='name~^nc183-' --format='value(name,region.basename())' 2>/dev/null | awk '$1 ~ /^nc183-/' || true)"
L142: [ "$confirm" = 1 ] || die "listed only. Re-run with --confirm after the owner confirms this exact list."
L143: printf '%s\n' "$inst" | while read -r n z; do if [ -n "$n" ] && [[ "$n" =~ $OWNED_RE ]]; then g compute instances delete "$n" --zone="$z" --delete-disks=all >/dev/null; fi; done
L144: printf '%s\n' "$addr" | while read -r n r; do if [ -n "$n" ] && [[ "$n" =~ $OWNED_RE ]]; then g compute addresses delete "$n" --region="$r" >/dev/null; fi; done
L146: printf '%s\n' "$sub" | while read -r n r; do if [ -n "$n" ] && [[ "$n" =~ $OWNED_RE ]]; then g compute networks subnets delete "$n" --region="$r" >/dev/null; fi; done
L151: case "${1:-}" in
L152: plan) shift; cmd_plan "$@" ;;
L153: apply) shift; cmd_apply "$@" ;;
L154: status) shift; cmd_status "$@" ;;
L155: ssh) shift; cmd_ssh "$@" ;;
L156: teardown) shift; cmd_teardown "$@" ;;
L157: *) die "usage: $0 plan | apply --confirm-cost --g1-file FILE | status | ssh NAME CMD | teardown --confirm" ;;
```

## scripts/ha-cloud/ha-r09a-node-recreate.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dport`, `--from`, `--name`, `--no-tty`, `--policy`, `--provider`, `--to-ports`

```text
L2: # R09A (spec 183): (re)create the `netclaw-node` sandbox on a Border VM and start it. Run ON the VM (ssh), not locally.
L16: sudo iptables -t nat -C PREROUTING -d "$NODE_IP"/32 -p tcp --dport 443 -j REDIRECT --to-ports 8443 2>/dev/null || sudo iptables -t nat -A PREROUTING -d "$NODE_IP"/32 -p tcp --dport 443 -j REDIRECT --to-ports 8443
L18: setsid nohup openshell sandbox create --name netclaw-node --from nc183-node:4 --policy /tmp/policy.yaml --provider nc183-anthropic --no-tty -- bash -c 'while [ ! -f /sandbox/nc182/START ]; do sleep 1; done; exec env NETCLAW_R09A_LAB_RUN_SCRIPT=1 /opt/nc182/venv/bin/python -B /sandbox/nc182/bin/r09a_node_run.py' > /tmp/create.log 2>&1 < /dev/null &
```

## scripts/ha-cloud/ha-r09a-vm-bootstrap.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--advertise-client-urls`, `--auto-compaction-mode`, `--auto-compaction-retention`, `--cap-drop`, `--cert-file`, `--client-cert-auth`, `--connector`, `--data-dir`, `--detection-strategy`, `--dport`, `--election-timeout`, `--filter`, `--format`, `--heartbeat-interval`, `--ignore-scripts`, `--initial-advertise-peer-urls`, `--initial-cluster`, `--initial-cluster-state`, `--initial-cluster-token`, `--key-file`, `--label`, `--listen-client-urls`, `--listen-peer-urls`, `--local`, `--log-level`, `--memory`, `--mode`, `--name`, `--network`, `--no-audit`, `--no-fund`, `--no-restart`, `--no-same-owner`, `--non-interactive`, `--now`, `--peer-cert-file`, `--peer-client-cert-auth`, `--peer-key-file`, `--peer-trusted-ca-file`, `--prefix`, `--proto`, `--quota-backend-bytes`, `--restart`, `--scanner-mode`, `--security-opt`, `--show-keys`, `--strip-components`, `--tls-min-version`, `--tlsv1`, `--trusted-ca-file`, `--user`, `--version`, `--with-colons`, `--yes`

```text
L12: #    and `openshell gateway add https://127.0.0.1:17670 --local`.
L50: systemctl enable --now chrony >/dev/null 2>&1 || true
L62: major="$(docker --version 2>/dev/null | sed -E 's/Docker version ([0-9]+).*/\1/' || true)"
L67: curl -fsSL --proto '=https' --tlsv1.2 https://download.docker.com/linux/ubuntu/gpg -o /tmp/docker.asc
L69: keys="$( { gpg --show-keys --with-colons /tmp/docker.asc 2>/dev/null || true; } | awk -F: '$1=="pub"{p=1; next} p&&$1=="fpr"{print $10; p=0}')"
L78: systemctl enable --now docker >/dev/null 2>&1
L79: major="$(docker --version | sed -E 's/Docker version ([0-9]+).*/\1/')"
L93: curl -fsSL --proto '=https' --tlsv1.2 \
L105: as_op systemctl --user daemon-reload
L106: as_op systemctl --user enable openshell-gateway >/dev/null 2>&1 || true
L107: as_op systemctl --user restart openshell-gateway
L108: for _ in $(seq 1 30); do as_op systemctl --user is-active openshell-gateway >/dev/null 2>&1 && break; sleep 2; done
L109: as_op systemctl --user is-active openshell-gateway >/dev/null 2>&1 || die "openshell-gateway not active (journalctl --user -u openshell-gateway)"
L111: as_op openshell gateway add "$GATEWAY_ENDPOINT" --local --name node >/dev/null 2>&1 || true
L118: line="$(curl -fsSL --proto '=https' --tlsv1.2 "$base/SHASUMS256.txt" | grep 'linux-x64.tar.xz$')"
L120: curl -fsSL --proto '=https' --tlsv1.2 "$base/$file" -o /tmp/node.tar.xz
L122: install -d -m 0755 "$OPT/node"; tar -xJf /tmp/node.tar.xz -C "$OPT/node" --strip-components=1 --no-same-owner; rm -f /tmp/node.tar.xz
L129: as_op npm install --prefix "$OP_HOME/oc" --ignore-scripts --no-audit --no-fund "openclaw@$OPENCLAW_VERSION" >/tmp/oc.log 2>&1 || die "openclaw install failed"
L131: if ! as_op defenseclaw --version 2>/dev/null | grep -q "$DEFENSECLAW_VERSION"; then
L134: curl -fsSL --proto '=https' --tlsv1.2 -o "$dir/install.sh" "$base/install.sh"
L135: curl -fsSL --proto '=https' --tlsv1.2 -o "$dir/checksums.txt" "$base/checksums.txt"
L138: as_op bash "$dir/install.sh" --yes --connector openclaw >/tmp/dc-install.log 2>&1 || { tail -5 /tmp/dc-install.log >&2; die "DefenseClaw install failed"; }
L141: as_op defenseclaw --version 2>/dev/null | grep -q "$DEFENSECLAW_VERSION" || die "DefenseClaw $DEFENSECLAW_VERSION not found after install"
L142: as_op defenseclaw init --connector openclaw --non-interactive --yes --scanner-mode local >/tmp/dc-init.log 2>&1 || true
L143: as_op defenseclaw setup guardrail --connector openclaw --mode action --scanner-mode local \
L144: --detection-strategy regex_only --non-interactive --no-restart >/tmp/dc-guardrail.log 2>&1 \
L158: ExecStart=/bin/sh -c 'iptables -N DOCKER-USER 2>/dev/null || true; for p in udp tcp; do iptables -C DOCKER-USER -d 169.254.169.254 -p $p --dport 53 -j ACCEPT 2>/dev/null || iptables -I DOCKER-USER 1 -d 169.254.169.254 -p $p --dport 53 -j ACCEPT; done; iptables -C DOCKER-USER -d 169.254.169.254 -j REJECT 2>/dev/null || iptables -A DOCKER-USER -d 169.254.169.254 -j REJECT'
L162: systemctl daemon-reload; systemctl enable --now nc183-metadata-block.service >/dev/null 2>&1
L175: docker run -d --name nc183-etcd --restart unless-stopped --network host \
L176: --label netclaw.spec=183 --label "netclaw.owner=$name" \
L177: --user "$uid:$gid" --memory 1g --cap-drop ALL --security-opt no-new-privileges -e GOMEMLIMIT=768MiB \
L179: "$ETCD_IMAGE" /usr/local/bin/etcd --name "v$idx" --data-dir /data \
L180: --listen-client-urls "https://$internal:12379,https://127.0.0.1:12379" --advertise-client-urls "https://$internal:12379" \
L181: --listen-peer-urls "https://$internal:2380" --initial-advertise-peer-urls "https://$internal:2380" \
L182: --initial-cluster "$cluster" --initial-cluster-token "$name" --initial-cluster-state new \
L183: --cert-file /pki/server.crt --key-file /pki/server.key --trusted-ca-file /pki/client-ca.crt --client-cert-auth=true \
L184: --peer-cert-file /pki/peer.crt --peer-key-file /pki/peer.key --peer-trusted-ca-file /pki/peer-ca.crt --peer-client-cert-auth=true \
L185: --tls-min-version=TLS1.3 --heartbeat-interval "$hb" --election-timeout "$el" \
L186: --quota-backend-bytes 134217728 --auto-compaction-mode periodic --auto-compaction-retention 10m --log-level warn >/dev/null
L188: docker ps --filter name=nc183-etcd --format '{{.Names}} {{.Status}}'
L195: printf 'docker:    %s\n' "$(docker --version)"
L196: printf 'openshell: %s\n' "$(as_op openshell --version 2>&1 | head -1)"
L197: printf 'gateway:   %s\n' "$(as_op systemctl --user is-active openshell-gateway 2>&1)"
L198: printf 'defenseclaw: %s\n' "$(as_op defenseclaw --version 2>&1 | head -1)"
L199: printf 'openclaw:  %s\n' "$(as_op openclaw --version 2>&1 | head -1)"
L202: echo "--- openshell status"; as_op openshell status 2>&1 | head -12
L205: case "$STAGE" in
L206: all) stage_base; stage_openshell; stage_defenseclaw; stage_metadata; stage_etcd; stage_check ;;
L207: base) stage_base ;;
L208: openshell) stage_openshell ;;
L209: defenseclaw) stage_defenseclaw ;;
L210: metadata) stage_metadata ;;
L211: etcd) stage_etcd ;;
L212: check) stage_check ;;
L213: *) die "usage: $0 [all|base|openshell|defenseclaw|metadata|etcd|check]" ;;
```

## scripts/ha-cloud/ha-r10-acme-hook.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L8: action, fqdn = sys.argv[1], sys.argv[2].rstrip('.')
L9: value = sys.argv[-1]
```

## scripts/ha-cloud/ha-r10-build-group.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--accept-tos`, `--access`, `--allow`, `--apply`, `--cacert`, `--cert`, `--code`, `--conversation-home`, `--days`, `--description`, `--destination-port-ranges`, `--direction`, `--dns`, `--domains`, `--dry-run`, `--email`, `--endpoints`, `--file`, `--format`, `--get`, `--guard-config`, `--hud-tar`, `--id6`, `--installation-id`, `--ip`, `--key`, `--label`, `--local-root`, `--network`, `--no-same-owner`, `--node`, `--node-spec`, `--nodes`, `--nsg-name`, `--out`, `--out-dir`, `--output`, `--path`, `--peer-dir`, `--peer-root`, `--peer-summary`, `--policy-dir`, `--priority`, `--project`, `--protocol`, `--provider`, `--query`, `--quiet`, `--region`, `--require-inputs`, `--root`, `--run-date`, `--sandbox`, `--source-address-prefixes`, `--source-manifest`, `--source-ranges`, `--source-tar`, `--state-dir`, `--tags`, `--target-tags`, `--vm-prefix`, `--workspace-config`, `--workspace-tar`, `--zone`

```text
L3: #   PROVIDER=azure|gcp GROUP=az|gc R10_RUN_ID=<id> bash scripts/ha-cloud/ha-r10-build-group.sh [--dry-run] <step>
L23: #   CODES (default "nne1 ew1 ase1")  R10_ADMISSION_MS (4500)  EV (default ~/.local/share/netclaw/r10-run-$R10_RUN_ID)
L27: # --dry-run prints every provider/remote/local command and changes nothing (no cloud, DNS or file writes under $EV).
L32: for a in "$@"; do if [ "$a" = "--dry-run" ]; then DRY=1; else args+=("$a"); fi; done
L35: case "$PROVIDER" in azure) GROUP="${GROUP:-az}"; PHASE="${PHASE:-p3-ha}";; gcp) GROUP="${GROUP:-gc}"; PHASE="${PHASE:-gc-ha}";; *) echo "unknown PROVIDER $PROVIDER" >&2; exit 2;; esac
L43: case "$GCP_VM_PREFIX" in nc198-*) ;; *) echo "GCP_VM_PREFIX must start with nc198- (watchdog scope)" >&2; exit 2;; esac
L44: GEXTRA=(--project "$GCP_PROJECT" --vm-prefix "$GCP_VM_PREFIX")
L48: DRYFLAG=""; [ "$DRY" = 1 ] && DRYFLAG="--dry-run"
L57: nodes_file() { # real file when present; in --dry-run a placeholder set so later steps can print their commands
L61: grp() { "$PY" "$here/labs/ha/r10_group.py" "$1" --provider "$PROVIDER" --run-date "$DATE" --nodes "$(nodes_file)" ${GEXTRA[@]+"${GEXTRA[@]}"} "${@:2}"; }
L70: etcd_host() { grp node-spec --code "$1" | "$PY" -c "import json,sys;print(json.load(sys.stdin)['etcd'][0].rsplit(':',1)[0])"; }
L81: priv="$(az network nic show -g "rg-nc198-$PHASE" -n "$(az vm show -g "rg-nc198-$PHASE" -n "nc198-$PHASE-$c" --query 'networkProfile.networkInterfaces[0].id' -o tsv | xargs basename)" --query 'ipConfigurations[0].privateIPAddress' -o tsv)"
L83: priv="$(gcloud compute instances describe "$GCP_VM_PREFIX-$c" --zone "$("$PY" -c "import r10_group as g;print(g.GCP_ZONES['$c'])")" --project "$GCP_PROJECT" --format='value(networkInterfaces[0].networkIP)')"
L92: run az network private-dns zone create -g "$rg" -n "$Z" --tags $tags -o none
L94: run az network private-dns link vnet create -g "$rg" -z "$Z" -n "link-$c" -v "vnet-nc198-$PHASE-$c" -e false --tags $tags -o none
L114: # The third --node field is the etcd/peer TLS name (internal host), so the voter certificate carries it.
L115: run env R10_ADMISSION_MS="$ADM" "$PY" "$here/labs/ha/r10_prepare.py" prepare --root "$G" $(grp prepare-args) --state-dir /sandbox/nc182 --sandbox
L121: for c in "${CODES[@]}"; do a+=(--id6 "$c=$(id6_of "$c")" --ip "$c=$(field "$c" 2)"); done
L122: run "$PY" "$here/scripts/ha-cloud/ha-dns-godaddy.py" "${a[@]}" apply --apply
L134: if [ "$DRY" = 1 ]; then say "+ GODADDY_PAT=<read from ~/.openclaw/.env at run time> R10_DNS_NAMES=$names EXEC_PATH=$G/acme-hook.sh lego --accept-tos --email <R10_ACME_EMAIL> --path $G/lego-$c --dns exec --dns.propagation-wait 90s --domains $d run"; return; fi
L136: GODADDY_PAT="$("$PY" "$here/scripts/write-env.py" --get "$HOME/.openclaw/.env" GODADDY_PAT)" R10_DNS_NAMES="$names" EXEC_PATH="$G/acme-hook.sh" \
L137: "${LEGO:-$HOME/.openclaw/n2n/bin/lego}" --accept-tos --email "$R10_ACME_EMAIL" --path "$G/lego-$c" --dns exec --dns.propagation-wait 90s --domains "$d" run > "$EV/lego-$c.log" 2>&1; }
L146: PEERARGS=(--peer-summary "$PEER_GEN/summary.json"); PAYARGS=(--peer-dir "$G/peer-config")
L147: run rm -rf "$G/peer-config"; run "$PY" "$here/labs/ha/r10_group.py" peer-config --local-root "$G" --peer-root "$PEER_GEN" --label "${PEER_LABEL:?PEER_LABEL}" --out "$G/peer-config"
L149: run "$PY" "$here/labs/ha/r09_workspace.py" pack --out "$G/workspace-backend.tar"
L153: if [ "$DRY" = 1 ]; then say "+ $(grp node-spec --code "$c" "${PEERARGS[@]}") > $EV/spec-$c.json"; else grp node-spec --code "$c" "${PEERARGS[@]}" > "$EV/spec-$c.json"; fi
L156: if [ "$PROVIDER" = azure ]; then region="$(az vm show -g "rg-nc198-$PHASE" -n "nc198-$PHASE-$c" --query location -o tsv)"
L159: run "$PY" "$here/labs/ha/r09a_policy.py" render --node-spec "$EV/spec-$c.json" --out "$G/policy/out-$c"
L160: run "$PY" "$here/labs/ha/r09_workspace.py" render --installation-id "$(iid_of "$c")" --conversation-home /sandbox/.openclaw --out-dir "$G/workspace-$c"
L161: run "$PY" "$here/labs/ha/r10_payload.py" --root "$G" --code "$c" --dns "$(dns_of "$c")" --policy-dir "$G/policy/out-$c" \
L162: --guard-config "$G/guard/node-guard-config.yaml" --workspace-config "$G/workspace-$c/workspace.backend.json" --region "$region" "${PAYARGS[@]}"
L168: run "$PY" "$here/labs/ha/r09a_image.py" context --out "$G/image-ctx" --source-tar "$G/source.tar" --source-manifest "$G/source-manifest.json" \
L169: --hud-tar "$G/hud-source.tar" --workspace-tar "$G/workspace-backend.tar" --require-inputs
L196: openshell provider profile import --file /tmp/p.yaml 2>&1 | tail -2"
L208: cl ssh "$c" "sudo install -d -m 700 -o $RU /var/lib/nc183 && sudo tar xzf /tmp/hostin-$c.tgz -C /var/lib/nc183 --no-same-owner 2>&1 | grep -v xattr; sudo chown -R $RU /var/lib/nc183; sudo NC183_USER=$RU bash /tmp/ha-r09a-vm-bootstrap.sh etcd 2>&1 | tail -1"; }
L211: health() { cl ssh "$1" "sleep 20; docker exec nc183-etcd etcdctl --endpoints=https://127.0.0.1:12379 --cacert=/pki/client-ca.crt --cert=/pki/server.crt --key=/pki/server.key endpoint health 2>&1 | tail -1"; }
L264: for c in "${CODES[@]}"; do run az network nsg rule create -g "rg-nc198-$PHASE" --nsg-name "nsg-nc198-$PHASE-$c" -n fed7445 --priority 130 --access Allow --protocol Tcp --destination-port-ranges 7445 --source-address-prefixes $src --output none; done
L266: run gcloud compute firewall-rules create "$GCP_VM_PREFIX-allow-fed" --project="$GCP_PROJECT" --network="${GCP_NETWORK:-default}" --direction=INGRESS --allow=tcp:7445 --source-ranges="${src// /,}" --target-tags="nc198-$PHASE" --description="netclaw-spec=198 run-id=$RUN" --quiet
L270: # --- live-test steps (takeover and rotation); each takes one node code -------------------------------------------------------
L286: if [ "$DRY" = 1 ]; then say "+ lego renew --days 100 --path $G/lego-$c --dns exec ...; r10_payload.py --code $c; recreate + START $c; compare serials"; return; fi
L287: GODADDY_PAT="$("$PY" "$here/scripts/write-env.py" --get "$HOME/.openclaw/.env" GODADDY_PAT)" R10_DNS_NAMES="$names" EXEC_PATH="$G/acme-hook.sh" \
L288: "${LEGO:-$HOME/.openclaw/n2n/bin/lego}" --accept-tos --email "${R10_ACME_EMAIL:?R10_ACME_EMAIL}" --path "$G/lego-$c" --dns exec --dns.propagation-wait 90s --domains "$d" renew --days 100 > "$EV/lego-renew-$c.log" 2>&1 || { echo "renew failed (see $EV/lego-renew-$c.log)"; return 1; }
L289: "$PY" "$here/labs/ha/r10_payload.py" --root "$G" --code "$c" --dns "$d" --policy-dir "$G/policy/out-$c" \
L290: --guard-config "$G/guard/node-guard-config.yaml" --workspace-config "$G/workspace-$c/workspace.backend.json" >/dev/null
```

## scripts/ha-cloud/ha-r10-deploy-gen.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cert`, `--hud-tar`, `--key`, `--no-pager`

```text
L18: retry ssh_ "$c" "sudo systemctl stop nc182-hud nc182-border 2>/dev/null; sudo journalctl -u nc182-border --no-pager > /tmp/border-$c.log 2>/dev/null; sudo tar czf /tmp/prev-$c.tgz -C /var/lib nc182 2>/dev/null; sudo chmod 644 /tmp/prev-$c.tgz /tmp/border-$c.log" >/dev/null
L36: retry ssh_ "$c" "sudo /opt/nc182/venv/bin/python -B /tmp/r09_vm_hud.py --hud-tar /tmp/hud-source.tar --cert /tmp/$d.crt --key /tmp/$d.key; sudo shred -u /tmp/$d.key /tmp/$d.crt; sudo bash /tmp/ha-r09-vm-units.sh hud; sleep 6; systemctl is-active nc182-hud" | grep -o 'prepare_exit": [0-9]*\|^active\|inactive\|failed' | tr '\n' ' ' | sed "s/^/$c hud: /"; echo
```

## scripts/ha-cloud/ha-r10-members.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--build`, `--contract`, `--deployment`, `--env`, `--flavor`, `--get`, `--netbox-url`, `--root`, `--yes-network`

```text
L12: case "$verb" in
L13: build)
L16: NT="$(python3 scripts/write-env.py --get ~/.openclaw/.env NETBOX_TOKEN)"; NU="$(python3 scripts/write-env.py --get ~/.openclaw/.env NETBOX_URL)"
L17: AK="$(python3 scripts/write-env.py --get "${R10_ENV_FILE:-$here/.env}" ANTHROPIC_API_KEY)"
L19: R identity --root "$M" --deployment "$GEN" --flavor "$flavor" >/dev/null 2>&1 && R freeze --root "$M" >/dev/null 2>&1 && R python-env --root "$M" >/dev/null 2>&1 || { echo "$n: base step failed"; return 1; }
L20: case "$flavor" in
L21: netbox) [ -n "$NVENV" ] || { echo "no NetBox MCP env (set R10_NETBOX_ENV or build one with: r09_member.py netbox-env --build --yes-network)"; return 1; }
L22: R netbox-env --root "$M" --env "$NVENV" >/dev/null 2>&1 && NETBOX_TOKEN="$NT" ANTHROPIC_API_KEY="$AK" R artifacts --root "$M" --netbox-url "$NU" >/dev/null 2>&1;;
L23: subnet|pyats) ANTHROPIC_API_KEY="$AK" R artifacts --root "$M" >/dev/null 2>&1;;
L24: *) echo "$n: flavor $flavor refused (hosted flavors only: netbox, subnet, pyats)"; return 1;;
L26: R materialize --root "$M" >/dev/null 2>&1 && R validate --root "$M" 2>&1 | grep -c '"valid"' | sed "s/^/$n valid=/"
L29: start)
L32: (cd "$H" && env -i PATH=/usr/bin:/bin:/usr/local/bin HOME="$H" nohup "$P" -I -B "$M/source/scripts/protected-role.py" --contract "$M/contract.json" run > "$EV/member-$n.log" 2>&1 &); done; echo "started $#";;
L33: stop) : "${RUN:?R10_RUN_ID}"; "$PY" "$here/labs/ha/r10_processes.py" --root "$EV";;
L34: *) echo "unknown verb" >&2; exit 2;;
```

## scripts/ha-cloud/ha-r10-mesh-up.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--from`, `--gcp-firewall`, `--gcp-project`, `--members`, `--provider`

```text
L4: #     bash scripts/ha-cloud/ha-r10-mesh-up.sh [--from <step>] [--members "netbox:1 netbox:2 subnet:sn1 ..."]
L13: while [ $# -gt 0 ]; do case "$1" in --from) FROM="$2"; shift 2;; --members) MEMBERS="$2"; shift 2;; *) echo "unknown arg $1" >&2; exit 2;; esac; done
L28: bash scripts/ha-cloud/ha-r10-run-init.sh "$GC_RUN" "${R10_HOURS:-8}" --gcp-project "${GCP_PROJECT:-netclaw-506315}" \
L29: --gcp-firewall "$GC_PREFIX-owner" --gcp-firewall "$GC_PREFIX-mesh" --gcp-firewall "$GC_PREFIX-allow-fed" >/dev/null
L33: R10_RUN_ID="$GC_RUN" GCP_VM_PREFIX="$GC_PREFIX" R10_GO=p3-ha-gc R10_SIZE="$R10_SIZE_GCP" R10_RATE_USD_PER_H=0.12 bash scripts/ha-cloud/ha-r10-phase.sh up p3-ha-gc nne1 ew1 ase1 --provider gcp
L45: case "$s" in
L46: vms) step_vms;;
L47: members)
L52: *) run_step "$s";;
```

## scripts/ha-cloud/ha-r10-node-recreate.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dport`, `--from`, `--name`, `--no-tty`, `--policy`, `--provider`, `--to-ports`

```text
L2: # R10 (spec 198): (re)create the `netclaw-node` sandbox for the FULL-STACK runner. Run ON the VM (ssh), not locally.
L13: sudo iptables -t nat -C PREROUTING -d "$NODE_IP"/32 -p tcp --dport 443 -j REDIRECT --to-ports 8443 2>/dev/null || sudo iptables -t nat -A PREROUTING -d "$NODE_IP"/32 -p tcp --dport 443 -j REDIRECT --to-ports 8443
L15: setsid nohup openshell sandbox create --name netclaw-node --from "$IMAGE" --policy /tmp/policy.yaml --provider nc183-anthropic --no-tty -- bash -c 'while [ ! -f /sandbox/nc182/START ]; do sleep 1; done; exec /opt/nc182/venv/bin/python -B /sandbox/nc182/bin/r10_node_run.py' > /tmp/create.log 2>&1 < /dev/null &
```

## scripts/ha-cloud/ha-r10-openshell-provider.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--credential`, `--name`, `--type`

```text
L11: "export PATH=\$HOME/.local/bin:\$PATH; IFS= read -r K; ANTHROPIC_API_KEY=\"\${K#ANTHROPIC_API_KEY=}\" openshell provider create --name $name --type ${PTYPE:-anthropic} --credential ANTHROPIC_API_KEY 2>&1 | sed -E 's/(sk-ant-)[A-Za-z0-9_-]+/\\1<redacted>/g' | tail -4; unset K"
```

## scripts/ha-cloud/ha-r10-phase.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--dry-run`, `--hours`, `--provider`

```text
L2: # Spec 198 phase runner: ha-r10-phase.sh <up|status|down> <phase> [codes...] [--provider azure|gcp] [--dry-run]
L3: # up   : refuses unless R10_GO=<phase> (the owner's explicit go) or --dry-run; each VM is ledger-gated ($15 pause, $25 ceiling).
L11: while [ $# -gt 0 ]; do case "$1" in --provider) provider="$2"; shift 2;; --dry-run) dry="--dry-run"; shift;; *) codes+=("$1"); shift;; esac; done
L16: case "$verb" in
L17: up)
L22: ledger start "$phase" "$provider-$c" "$RATE" --hours "${R10_MAX_HOURS:-8}" || { echo "ledger stopped the phase before $c" >&2; exit 3; }
L27: status) ledger status; cloud list "$phase" ;;
L28: down)
L33: *) echo "unknown verb $verb" >&2; exit 2 ;;
```

## scripts/ha-cloud/ha-r10-place-provider-key.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/ha-cloud/ha-r10-preflight.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/ha-cloud/ha-r10-push.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--bundle`, `--refreeze`, `--source-manifest-file`, `--source-manifest-sha256`, `--source-tar`

```text
L13: ssh "sudo mv /tmp/$code.tar /tmp/bundle.tar && sudo /opt/nc182/venv/bin/python -B /tmp/r09_vm_finalize.py --source-tar /tmp/source.tar --bundle /tmp/bundle.tar --source-manifest-sha256 $msha --source-manifest-file /tmp/source-manifest.json --refreeze && sudo cp /tmp/etcd-owned.json /tmp/cluster.json /var/lib/nc182/ && sudo chown nc182:nc182 /var/lib/nc182/etcd-owned.json /var/lib/nc182/cluster.json && sudo chmod 600 /var/lib/nc182/etcd-owned.json /var/lib/nc182/cluster.json"
```

## scripts/ha-cloud/ha-r10-remove-provider-key.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/ha-cloud/ha-r10-run-fini.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--filter`, `--format`, `--project`, `--query`, `--tag`

```text
L5: n="$(az resource list --tag "run-id=$run" --query 'length(@)' -o tsv)"
L8: g="$(gcloud compute instances list --project "$R10_GCP_PROJECT" --filter "labels.run-id=$run" --format='value(name)' | wc -l | tr -d ' ')"
L9: a="$(gcloud compute addresses list --project "$R10_GCP_PROJECT" --filter "labels.run-id=$run" --format='value(name)' | wc -l | tr -d ' ')"
```

## scripts/ha-cloud/ha-r10-run-init.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--gcp-firewall`, `--gcp-project`, `--query`

```text
L3: #   ha-r10-run-init.sh <run-id> <hours> [<resource-group>...] [--gcp-project <project> [--gcp-firewall <nc198-name>]...]
L4: # GCP scope: instances and addresses labelled netclaw-spec=198 + run-id=<run-id> (the GCP driver applies both labels when
L6: # The watchdog deletes ONLY the listed groups, and only if they carry tags netclaw-spec=198 and run-id=<run-id>,
L11: while [ "$#" -gt 0 ]; do case "$1" in
L12: --gcp-project) gproj="${2:?project}"; shift 2;;
L13: --gcp-firewall) case "${2:?name}" in nc198-*) gfw+=("$2");; *) echo "refused: firewall $2 is not nc198-" >&2; exit 2;; esac; shift 2;;
L14: *) case "$1" in rg-nc198-*) groups+=("$1");; *) echo "refused: $1 is not an rg-nc198- group" >&2; exit 2;; esac; shift;;
L16: [ "${#groups[@]}" -gt 0 ] || [ -n "$gproj" ] || { echo "at least one resource group or --gcp-project" >&2; exit 2; }
L22: sub=""; azbin=""; if [ "${#groups[@]}" -gt 0 ]; then sub="$(az account show --query id -o tsv)"; azbin="$(command -v az)"; fi
```

## scripts/ha-cloud/ha-r10-teardown-all.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--export`

```text
L15: python3 labs/ha/r10_cleanup.py "$root/watchdog-manifest.json" --export "$R10_EXPORT" --apply
```

## scripts/ha-cloud/ha-rtt-estimate.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`, `--round-trips`

```text
L51: argparse.ArgumentParser(description=__doc__)
L52: ap.add_argument("--round-trips", type=int, default=SEQUENTIAL_ROUND_TRIPS)
L53: ap.add_argument("--json", action="store_true")
```

## scripts/hud-launch.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--add`, `--dry-run`, `--home`, `--installation`, `--port`, `--print`, `--runtime`, `--source`

```text
L19: const args=process.argv.slice(2), env={...process.env};
L56: if(!['start','managed','status','--dry-run'].includes(mode)) throw Error('Usage: netclaw hud [start|managed|status|open [--print]|select KIND HOME] [--runtime KIND --home PATH] [--dry-run]');
```

## scripts/hud-node-version.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L9: if(process.argv[1]===fileURLToPath(import.meta.url) && !supportsHudNode()) {
```

## scripts/import-env.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--runtime`, `--source`, `--target`

```text
L99: argparse.ArgumentParser(description=__doc__)
L100: parser.add_argument('--source', type=Path, default=ROOT / '.env')
L101: parser.add_argument('--target', type=Path, help='Override the runtime dotenv path')
L102: parser.add_argument('--runtime', choices=('openclaw', 'hermes'), default=os.environ.get('NETCLAW_RUNTIME', 'openclaw'))
L103: parser.add_argument('--apply', action='store_true', help='Write missing settings; default is preview only')
```

## scripts/in2n-border-workspace.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--live-workspace`, `--members`, `--on-demand`, `--out`, `--risk`

```text
L131: argparse.ArgumentParser()
L132: ap.add_argument("--risk", required=True)
L133: ap.add_argument("--members", default="", help="always-on member names, comma-sep")
L134: ap.add_argument("--on-demand", default="", help="on-demand member names, comma-sep")
L135: ap.add_argument("--live-workspace", default="~/.openclaw/workspace")
L136: ap.add_argument("--out", default=None)
L16: Usage:
```

## scripts/in2n-coldstart.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L12: Usage:
L85: argv = sys.argv[1:] if argv is None else argv
L87: print("usage: in2n-coldstart.py <instance>", file=sys.stderr)
```

## scripts/in2n-member-home.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--agent`, `--allow-dangerous-tools`, `--anthropic-key-from`, `--border-config`, `--home`, `--local`, `--member`, `--member-env`, `--model`, `--provider`, `--provider-env`, `--risk`, `--runtime`, `--server`, `--spec`

```text
L719: argparse.ArgumentParser()
L720: ap.add_argument("--risk", required=True)
L721: ap.add_argument("--member", default=None, help="profile/member name, e.g. ipfabric "
                    "(with --spec: defaults to, and must equal, the spec's name)")
L723: ap.add_argument("--spec", default=None, help="member spec JSON file (spec 184)")
L724: ap.add_argument("--allow-dangerous-tools", action="store_true",
                    help="with --spec: permit dangerous built-in tools (exec, write, ...) the spec "
                         "allows; recorded in the member home")
L727: ap.add_argument("--runtime", choices=["hermes","openclaw"], default=None)
L728: ap.add_argument("--home", default=None)
L729: ap.add_argument("--model", default=None, help="override provider/model (Convergence defaults to selected primary; other profiles use tier)")
L730: ap.add_argument("--anthropic-key-from", "--provider-env", dest="anthropic_key_from", default=None,
                    help="provider credential env file (Convergence: explicit selected-provider references "
                         "only; a --spec member never gets a literal key: its openclaw.json references "
                         "${ANTHROPIC_API_KEY}, resolved from its --member-env)")
L734: ap.add_argument("--border-config", default=None)
L735: ap.add_argument("--member-env", default=None,
                    help="the member's private .env that component-launched servers load "
                         "(default: <home>/.env; never the Border's)")
L16: Usage: python3 scripts/in2n-member-home.py --risk johns-risk --member ipfabric \
```

## scripts/in2n-member.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--idle-exit`, `--local`, `--model`

```text
L196: argparse.ArgumentParser(description="iN2N lightweight member launcher")
L197: ap.add_argument("--idle-exit", type=int, default=int(os.environ.get("N2N_IDLE_EXIT_S", "0")),
                    help="exit after N idle seconds (cold/on-demand); 0 = always-on")
```

## scripts/in2n-migrate.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow-dangerous-tools`, `--border-endpoint`, `--hot`, `--idle-exit`, `--live-env`, `--local`, `--member-env`, `--model`, `--profile`, `--risk`, `--spec`, `--specs-only`, `--staging`

```text
L85: argparse.ArgumentParser(description="iN2N migration scaffold (generate-only)")
L86: ap.add_argument("--risk", default="johns-risk")
L87: ap.add_argument("--border-endpoint", default="127.0.0.1:11790")
L88: ap.add_argument("--staging", default=os.path.join(REPO, "migration-staging"))
L89: ap.add_argument("--hot", default="cml,pyats,ipfabric,viz",
                    help="comma-separated always-on members; the rest are cold/on-demand")
L91: ap.add_argument("--idle-exit", type=int, default=900,
                    help="idle seconds before a cold/on-demand member exits")
L93: ap.add_argument("--live-env", default=None)
L94: ap.add_argument("--spec", action="append", default=[],
                    help="member spec JSON file to stage as a member (spec 184); repeatable")
L96: ap.add_argument("--specs-only", action="store_true",
                    help="stage only the --spec members, not the offered profiles")
L98: ap.add_argument("--allow-dangerous-tools", action="store_true",
                    help="with --spec: accept specs that allow dangerous built-in tools (exec, "
                         "write, ...); the printed in2n-member-home.py command carries the flag")
L26: Usage:
```

## scripts/in2n-profiles.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--allow-dangerous-tools`, `--border-config`, `--hot`, `--member`, `--model`

```text
L10: Usage:
L1092: if cmd == "list":
L1097: elif cmd == "show" and len(argv) > 1:
L1103: elif cmd == "scope" and len(argv) > 1:
L1107: elif cmd == "spec" and len(argv) > 1:
L1152: sys.exit(_main(sys.argv[1:]))
```

## scripts/in2n-services.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--collect`, `--no-ask-password`, `--no-block`, `--now`, `--quiet`, `--system`, `--user`, `--wait`

```text
L709: argparse.ArgumentParser(description="iN2N durable-runtime service generator")
L710: ap.add_subparsers(dest="cmd", required=True)
L711: sub.add_parser('ngrok-unit', help='render selected Border ngrok unit; does not install or start it')
L713: parsers[3].add_argument("member", help="member id (<risk>/<name>) or bare name")
L717: sub.add_parser("coldstart", help="system cold-start template + polkit rule for "
                                            "on-demand members (spec 166; system scope)")
L719: cold.add_argument("action", choices=("install", "remove", "status"))
L712: sub.add_parser(name)
L715: p.add_argument("--system", action="store_true",
                       help="member units in the system manager via sudo -n (spec 165)")
L22: Usage:
L400: for member_id, launch_cmd in _always_on_members(risk):
L721: if (getattr(args, "system", False) or args.cmd == "coldstart") and os.geteuid() == 0:
```

## scripts/install-hermes-hud-agent.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--branch`, `--dep-overrides`, `--depth`, `--home`, `--no-security-overrides`, `--python`

```text
L11: argparse.ArgumentParser()
L11: parser.add_argument('--home',required=True)
L15: parser.add_argument('--dep-overrides',default=None,help='operator override file (adds/replaces entries; "!name" removes)')
L16: parser.add_argument('--no-security-overrides',action='store_true',default=None,help='install upstream pins (warns)')
```

## scripts/install-mcp-config.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--components`, `--config`, `--describe`, `--expected-managed-revision`, `--expected-revision`, `--output`, `--repo`, `--runtime-root`

```text
L161: argparse.ArgumentParser(description=__doc__)
L162: parser.add_argument('--repo', type=Path, required=True)
L163: parser.add_argument('--runtime-root', type=Path, required=True)
L164: parser.add_argument('--components', required=True)
L165: parser.add_argument('--output', type=Path)
L166: parser.add_argument('--describe', action='store_true')
L167: parser.add_argument('--expected-revision')
L168: parser.add_argument('--expected-managed-revision')
L169: parser.add_argument('--config', type=Path)
```

## scripts/install-pinned-artifact.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--destination`

```text
L72: argparse.ArgumentParser(description=__doc__)
L73: parser.add_argument('component', choices=['k8s'])
L74: parser.add_argument('--destination', required=True)
```

## scripts/install-pyats-genie.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check-only`, `--disable-pip-version-check`, `--index-url`, `--isolated`, `--no-user`, `--prefix`, `--upgrade`, `--venv`, `--version`, `--yes`

```text
L127: argparse.ArgumentParser(description=__doc__)
L128: parser.add_argument('--venv', default=str(Path.home() / '.netclaw' / 'pyats-venv'))
L129: parser.add_argument('--version', default=DEFAULT_VERSION, help='Exact pyATS/Genie release (default: %(default)s)')
L130: parser.add_argument('--yes', action='store_true', help='Approve package installation without a prompt')
L131: parser.add_argument('--upgrade', action='store_true', help='Explicitly allow changing the managed environment release')
L132: parser.add_argument('--check-only', action='store_true', help='Validate an existing environment without installing anything')
```

## scripts/install.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--add`, `--all`, `--arch`, `--check-provider`, `--components`, `--config`, `--failed-components`, `--full`, `--help`, `--install-daemon`, `--list`, `--new`, `--os`, `--output`, `--platform-only`, `--preflight`, `--probe`, `--profile`, `--runtime`, `--runtime-root`, `--tui`, `--user`, `--version`

```text
L6: # recorded in ~/.openclaw/netclaw-components.conf so setup.sh only asks for
L10: #   ./scripts/install.sh --profile recommended
L11: #   ./scripts/install.sh --components "pyats netbox gait"   # exact set (replaces manifest)
L12: #   ./scripts/install.sh --add "gns3 cml"                   # add to what's installed
L13: #   ./scripts/install.sh --all
L14: #   ./scripts/install.sh --list
L40: # `netclaw` launcher inherit the same choice. --runtime / the TUI can change it.
L52: echo "Usage: ./scripts/install.sh [options]"
L55: echo "  --runtime <name>          agent runtime to install: openclaw (default) or hermes"
L57: echo "  --profile <name>          install a profile without the TUI"
L59: echo "  --components \"id id ...\"  install an exact component list (see --list);"
L61: echo "  --add \"id id ...\"         install components on top of an existing install;"
L63: echo "  --all                     install everything ($TOTAL_COMPONENTS components)"
L64: echo "  --preflight               check the selection without installing anything"
L65: echo "  --list                    list all components and profiles, then exit"
L66: echo "  --help                    this help"
L96: case "$1" in
L97: --runtime)
L98: [ $# -ge 2 ] || { log_error "--runtime needs a value (openclaw|hermes)"; usage; exit 1; }
L99: case "$2" in
L100: openclaw|hermes) NETCLAW_RUNTIME="$2"; NETCLAW_RUNTIME_EXPLICIT=1; define_runtime ;;
L101: *) log_error "Unknown runtime: $2 (valid: openclaw, hermes)"; exit 1 ;;
L104: --profile)
L105: [ $# -ge 2 ] || { log_error "--profile needs a value"; usage; exit 1; }
L108: --components)
L109: [ $# -ge 2 ] || { log_error "--components needs a value"; usage; exit 1; }
L111: catalog_has "$id" || { log_error "Unknown component: $id (run --list to see valid ids)"; exit 1; }
L115: --add)
L116: [ $# -ge 2 ] || { log_error "--add needs a value"; usage; exit 1; }
L118: catalog_has "$id" || { log_error "Unknown component: $id (run --list to see valid ids)"; exit 1; }
L123: --all|--full)
L126: --preflight) PREFLIGHT_ONLY=1; shift ;;
L127: --list)  list_components; exit 0 ;;
L128: --help|-h) usage; exit 0 ;;
L129: *) log_error "Unknown option: $1"; usage; exit 1 ;;
L137: --os "$NETCLAW_OS" --arch "$NETCLAW_ARCH" --platform-only)" || exit 1
L177: DETECTED_OPENCLAW="$(openclaw --version 2>/dev/null | head -1 || true)"
L188: [ "$(systemctl --user is-active openclaw-gateway.service 2>/dev/null || true)" = "active" ]; then
L251: # --runtime / NETCLAW_RUNTIME was already given explicitly.
L259: case "$TUI_CHOICE" in
L260: 0) NETCLAW_RUNTIME="openclaw" ;;
L261: 1) NETCLAW_RUNTIME="hermes" ;;
L356: log_info "  ./scripts/install.sh --profile recommended"
L357: log_info "  ./scripts/install.sh --components \"pyats netbox gait\""
L358: log_info "  ./scripts/install.sh --add \"gns3 cml\"       # add to an existing install"
L359: log_info "  ./scripts/install.sh --all"
L369: # selections. Install it explicitly with --runtime hermes --add hermes-hud.
L498: # --add merges into the existing manifest; every other path records the
L509: # Top-level `netclaw` command (menu: TUI / installer / protocol peering)
L580: case "$id" in
L581: pyats)           verify_file "$name" "$PYATS_MCP_DIR/pyats_mcp_server.py" ;;
L582: junos)           verify_dir  "$name" "$JUNOS_MCP_DIR" ;;
L583: arista-cvp)      verify_dir  "$name" "$CVP_MCP_DIR" ;;
L584: f5)              verify_file "$name" "$F5_MCP_DIR/F5MCPserver.py" ;;
L585: catalyst-center) verify_file "$name" "$CATC_MCP_DIR/catalyst-center-mcp.py" ;;
L586: aruba-cx)        verify_dir  "$name" "$ARUBA_CX_MCP_DIR" ;;
L587: gnmi)            verify_dir  "$name" "$GNMI_MCP_DIR" ;;
L588: radkit)          verify_dir  "$name" "$RADKIT_MCP_DIR" ;;
L589: netbox)          verify_file "$name" "$NETBOX_MCP_DIR/src/netbox_mcp_server/server.py" ;;
L590: nautobot)        verify_dir  "$name" "$NAUTOBOT_MCP_DIR" ;;
L591: infrahub)        verify_cmd_or_module "$name" infrahub-mcp infrahub_mcp "pip3 install infrahub-mcp" ;;
L592: infoblox)        verify_cmd_or_module "$name" infoblox-ddi-mcp infoblox_ddi_mcp "pip3 install infoblox-ddi-mcp" ;;
L593: aci)             verify_file "$name" "$ACI_MCP_DIR/aci_mcp/main.py" ;;
L594: nso)             verify_cmd_or_module "$name" cisco-nso-mcp-server cisco_nso_mcp_server "requires Python 3.12+, pip3 install cisco-nso-mcp-server" ;;
L595: itential)        verify_cmd_or_module "$name" itential-mcp itential_mcp "pip3 install itential-mcp" ;;
L596: meraki)          verify_dir  "$name" "$MERAKI_MCP_DIR" ;;
L597: sdwan)           verify_dir  "$name" "$SDWAN_MCP_DIR" ;;
L598: prisma-sdwan)    verify_dir  "$name" "$PRISMA_SDWAN_MCP_DIR" ;;
L599: aap)             verify_dir  "$name" "$AAP_MCP_DIR" ;;
L600: ise)             verify_file "$name" "$ISE_MCP_DIR/src/ise_mcp_server/server.py" ;;
L601: fmc)             verify_dir  "$name" "$FMC_MCP_DIR" ;;
L602: panorama)        verify_cmd_or_module "$name" palo-alto-mcp palo_alto_mcp "pip3 install iflow-mcp-cdot65-palo-alto-mcp" ;;
L603: fortinet)        verify_file "$name" "$FORTINET_MCP_DIR/server.py" ;;
L604: greynoise-community) verify_file "$name" "$NETCLAW_DIR/mcp-servers/greynoise-community-mcp/server.py" ;;
L605: threatintel)     verify_file "$name" "$MCP_DIR/mcp-threatintel/dist/index.js" ;;
L606: bgp-intel)       verify_file "$name" "$BGP_INTEL_MCP_DIR/server.py" ;;
L607: checkpoint)      verify_dir  "$name" "$CHECKPOINT_MCP_DIR" ;;
L608: claroty)         verify_dir  "$name" "$CLAROTY_MCP_DIR" ;;
L609: nvd-cve)         verify_file "$name" "$NVD_MCP_DIR/mcp_nvd/main.py" ;;
L610: nmap)            verify_file "$name" "$NMAP_MCP_DIR/server.py" ;;
L611: fwrule)          verify_dir  "$name" "$FWRULE_MCP_DIR" ;;
L612: aws)             verify_runner "$name" uvx "6 servers run via uvx" ;;
L613: azure)           verify_dir  "$name" "$AZURE_NET_MCP_DIR" ;;
L614: gcp|cloudflare|terraform|vault|zscaler|datadog|jenkins|kubeshark|ue5|forward)
L616: grafana)         verify_runner "$name" uvx "runs via uvx mcp-grafana" ;;
L617: prometheus)      verify_runner "$name" prometheus-mcp-server "pip CLI entry point" ;;
L618: te-community)    verify_file "$name" "$TE_COMMUNITY_MCP_DIR/src/server.py" ;;
L619: te-official)     verify_runner "$name" npx "remote HTTP via npx mcp-remote" ;;
L620: suzieq)          verify_dir  "$name" "$SUZIEQ_MCP_DIR" ;;
L621: gtrace)          verify_runner "$name" gtrace "standalone Go binary" ;;
L622: cml)             verify_cmd_or_module "$name" cml-mcp cml_mcp "requires Python 3.12+, pip3 install cml-mcp" ;;
L623: containerlab)    verify_file "$name" "$CLAB_MCP_DIR/clab_mcp_server.py" ;;
L624: batfish)         verify_dir  "$name" "$BATFISH_MCP_DIR" ;;
L625: protocol)        verify_file "$name" "$PROTOCOL_MCP_DIR/server.py" ;;
L626: servicenow)      verify_file "$name" "$SERVICENOW_MCP_DIR/src/servicenow_mcp/cli.py" ;;
L627: github)          verify_runner "$name" docker "runs the GitHub MCP Docker image" ;;
L628: gitlab|msgraph|drawio-rfc)
L630: packet-buddy)    verify_file "$name" "$PACKET_BUDDY_MCP_DIR/server.py" ;;
L631: markmap)         verify_file "$name" "$MARKMAP_INNER/dist/index.js" ;;
L632: uml)             verify_dir  "$name" "$UML_MCP_DIR" ;;
L633: subnet-calc)     verify_file "$name" "$SUBNET_MCP_DIR/servers/subnetcalculator_mcp.py" ;;
L634: wikipedia)       verify_file "$name" "$WIKIPEDIA_MCP_DIR/main.py" ;;
L635: tts)             verify_file "$name" "$TTS_MCP_DIR/server.py" ;;
L636: twitter)         verify_file "$name" "$TWITTER_MCP_DIR/server.py" ;;
L637: twilio)          verify_file "$name" "$TWILIO_MCP_DIR/server.py" ;;
L638: gait)            verify_file "$name" "$GAIT_MCP_DIR/gait_mcp.py" ;;
L639: mempalace)       verify_cmd_or_module "$name" mempalace-mcp mempalace.mcp_server "MemPalace module or console entry point missing" ;;
L640: humanrail)       verify_file "$name" "$HUMANRAIL_MCP_DIR/server.py" ;;
L641: *)               log_info "$name: configured (no local artifact to check)"
L761: python3 "$SCRIPT_DIR/installer-readiness.py" --runtime "$RUNTIME" \
L762: --runtime-root "$NETCLAW_RUNTIME_ROOT" --config "$RUNTIME_CONFIG" \
L763: --components "$SELECTED" --failed-components "$FAILED_COMPONENTS $VERIFY_FAILED_COMPONENTS" \
L764: --output "$INSTALL_LOG_DIR/readiness.json" --probe --check-provider || READINESS_FAILED=1
L774: echo "  3. hermes chat                      # Talk to NetClaw (or: hermes --tui)"
L775: echo "  4. netclaw hud                      # Shared HUD; install --add hermes-hud first"
L781: echo "    ./scripts/install.sh --runtime hermes   # Add or remove MCP servers"
L785: echo "  3. openclaw chat --new              # Talk to NetClaw"
L788: echo "    openclaw onboard --install-daemon  # AI provider, gateway, channels"
L823: echo "    ./scripts/install.sh --add \"$(echo $PROBLEM_COMPONENTS | tr '\n' ' ' | sed 's/ $//')\""
```

## scripts/installer-preflight.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--arch`, `--components`, `--format`, `--install`, `--json`, `--os`, `--platform-only`, `--python`, `--runtime`, `--validate-policy`, `--version`

```text
L203: argparse.ArgumentParser(description=__doc__)
L204: parser.add_argument('--os', default='')
L205: parser.add_argument('--arch', default='')
L206: parser.add_argument('--python', default=os.environ.get('NETCLAW_PY', sys.executable))
L207: parser.add_argument('--components', default='')
L208: parser.add_argument('--platform-only', action='store_true')
L209: parser.add_argument('--validate-policy', action='store_true')
L210: parser.add_argument('--json', action='store_true')
L211: parser.add_argument('--runtime', choices=['openclaw', 'hermes'], default='openclaw')
```

## scripts/installer-readiness.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check-provider`, `--components`, `--config`, `--failed-components`, `--json`, `--output`, `--probe`, `--runtime`, `--runtime-root`, `--timeout`

```text
L266: argparse.ArgumentParser(description=__doc__)
L267: parser.add_argument('--runtime', choices=['openclaw','hermes'], default='openclaw')
L268: parser.add_argument('--runtime-root', type=Path, required=True)
L269: parser.add_argument('--config', type=Path, required=True)
L270: parser.add_argument('--components', required=True)
L271: parser.add_argument('--failed-components', default='')
L272: parser.add_argument('--output', type=Path, required=True)
L273: parser.add_argument('--probe', action='store_true')
L274: parser.add_argument('--check-provider', action='store_true')
L275: parser.add_argument('--timeout', type=float, default=25)
```

## scripts/integrations/ipfabric-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--get`, `--header`, `--max-time`, `--user`, `--version`

```text
L52: NODE_VERSION=$(node --version | sed 's/v//' | cut -d. -f1)
L54: log_error "Node.js >= 18 required. Found: $(node --version)"
L57: log_info "Node.js version: $(node --version)"
L152: IPFABRIC_HOST="$(python3 "$NETCLAW_DIR/scripts/write-env.py" --get "$OPENCLAW_ENV" IPFABRIC_HOST)"
L153: IPFABRIC_API_TOKEN="$(python3 "$NETCLAW_DIR/scripts/write-env.py" --get "$OPENCLAW_ENV" IPFABRIC_API_TOKEN)"
L160: if curl -sf --max-time 10 -o /dev/null -w "%{http_code}" \
L192: echo '    "args": ["-y", "mcp-remote", "${IPFABRIC_HOST}/mcp", "--header", "Authorization:${IPFABRIC_AUTH_HEADER}"],'
L224: echo "  Usage:"
L231: echo "    1. Restart OpenClaw gateway: systemctl --user restart openclaw-gateway.service"
```

## scripts/dev/isolation-suite.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--check`, `--detach`, `--exclude`, `--force`, `--junitxml`, `--manifest`, `--mutate`, `--no-keycloak`, `--only`, `--report`, `--runtime`, `--test`, `--test-name-pattern`, `--test-reporter`

```text
L255: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L256: ap.add_argument('--manifest', type=Path, default=MANIFEST)
L257: ap.add_argument('--report', type=Path, help='directory for isolation-report.json and .md')
L258: ap.add_argument('--only', action='append', choices=CONSIDERATIONS)
L259: ap.add_argument('--no-keycloak', action='store_true', help='local only: Keycloak tests become UNQUALIFIED (exit 3)')
L260: ap.add_argument('--runtime', action='append', choices=RUNTIMES, help='limit runtime-parametrized cases')
L261: ap.add_argument('--mutate', choices=CONSIDERATIONS, help='apply the canonical leak and expect the gate to fail')
L262: ap.add_argument('--check', action='store_true', help='validate the manifest only')
```

## scripts/enterprise/jev-adopt.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--config`, `--env-file`, `--repo`, `--restore`

```text
L73: argparse.ArgumentParser(description=__doc__)
L74: parser.add_argument('--config', required=True, type=Path, help='Discovered active Border OpenClaw config')
L75: parser.add_argument('--env-file', type=Path, help='Chosen runtime env file; required except restore')
L76: parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
L77: parser.add_argument('--apply', action='store_true')
L78: parser.add_argument('--restore', action='store_true')
```

## scripts/jev-audit/build_findings.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/jev-audit/candidates.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/jev-audit/common.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/jev-audit/fix_failure_behavior.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/jev-audit/sweep1_skill_health.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/jev-audit/sweep2_overlap_matrix.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/jev-audit/sweep3_coverage_gaps.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/enterprise/jev-border-adopt.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--restore`, `--workspace`

```text
L170: argparse.ArgumentParser(description=__doc__)
L171: parser.add_argument('--workspace', required=True, type=Path)
L173: group.add_argument('--apply', action='store_true')
L174: group.add_argument('--restore', type=Path, metavar='RECOVERY_JSON')
```

## scripts/jev-settings.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--case`, `--daily`, `--data-dir`, `--endpoint`, `--env-file`, `--expires-in`, `--task`

```text
L95: argparse.ArgumentParser(description=__doc__)
L96: parser.add_argument('--env-file', type=Path, default=Path.home()/'.openclaw/.env')
L97: parser.add_argument('--data-dir', type=Path)
L98: parser.add_subparsers(dest='command', required=True)
L99: subs.add_parser('setup')
L100: subs.add_parser('disable')
L101: subs.add_parser('status', help='Show local status without provider calls')
L102: subs.add_parser('task', help='Bind an originating task without resetting spending')
L103: bind.add_argument('task_id')
L104: subs.add_parser('limits', help='Set operator overrides; changes apply to subsequent calls')
L105: limits.add_argument('--daily', type=money)
L106: limits.add_argument('--case', type=money)
L107: limits.add_argument('--task', help='Bind --case override to this trusted runtime task ID')
L108: subs.add_parser('approve-disclosure', help='Approve the exact previewed request for one use')
L109: grant.add_argument('digest')
L110: grant.add_argument('--endpoint', required=True)
L111: grant.add_argument('--task', required=True)
L112: grant.add_argument('--expires-in', type=int, default=300)
```

## scripts/lib/azure-menu.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--disk-gb`, `--max-time`, `--regions`, `--size`

```text
L29: myip="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
L33: bash "$NETCLAW_DIR/scripts/ha-cloud/ha-r10-preflight.sh" --regions canadacentral,eastus2,swedencentral --size Standard_D2as_v7 --disk-gb 40 || {
```

## scripts/lib/catalog.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L170: case "$1" in
L171: minimal) echo "$PROFILE_MINIMAL" ;;
L172: recommended) echo "$PROFILE_RECOMMENDED" ;;
L173: cisco) echo "$PROFILE_CISCO" ;;
L174: multivendor) echo "$PROFILE_MULTIVENDOR" ;;
L175: cloud) echo "$PROFILE_CLOUD" ;;
L176: security) echo "$PROFILE_SECURITY" ;;
L177: labs) echo "$PROFILE_LABS" ;;
L178: observability) echo "$PROFILE_OBSERVABILITY" ;;
L179: full) catalog_ids | tr '\n' ' ' ;;
L180: *) return 1 ;;
```

## scripts/lib/claw-files.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--json`

```text
```

## scripts/lib/claw-process.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L387: if (process.argv[1] && path.resolve(process.argv[1]) === self) {
L389: if (process.argv[2] !== "run" || !process.argv[3] || !process.argv[4])
L391: await run(process.argv[3], process.argv[4]);
```

## scripts/lib/claw-services.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--force`, `--json`, `--no-legend`, `--no-pager`, `--no-probe`, `--property`, `--type`, `--user`

```text
```

## scripts/lib/claw-setup-services.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--home`, `--no-pager`, `--property`, `--role`, `--user`

```text
```

## scripts/lib/claw-systemd.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--json`, `--no-pager`, `--timeout`, `--user`

```text
```

## scripts/lib/common.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--detach`, `--field`, `--home`, `--no-checkout`, `--runtime`, `--source`, `--target`

```text
L22: python3 -B "$guard" --home "$RUNTIME_HOME"
L51: git clone --no-checkout "$url" "$dir" || return 1
L52: git -C "$dir" checkout --detach "$revision" || return 1
L78: # changes (e.g. after a --runtime flag or the TUI prompt).
L82: RUNTIME="$(python3 "$resolver" --field kind)" || return 1
L84: resolved_home="$(python3 "$resolver" --field home)" || return 1
L85: resolved_config="$(python3 "$resolver" --field configPath)" || return 1
L86: case "$RUNTIME" in
L87: openclaw)
L95: hermes)
L103: *)
L135: --source "$NETCLAW_DIR/.env" --target "$RUNTIME_ENV" --apply
L249: # re-derives after a --runtime flag or the TUI prompt. Idempotent.
```

## scripts/lib/convergence_member_policy.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/daemon-api.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--noproxy`

```text
L14: case "$line" in NETCLAW_DAEMON_API_KEY=*) printf '%s' "${line#NETCLAW_DAEMON_API_KEY=}" ;; *) return 1 ;; esac
L19: curl -s --noproxy '*' -H @<(printf 'X-NetClaw-Daemon-Key: %s\n' "$key") "$@"
```

## scripts/lib/equinix/policy.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/fetch-lego.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--version`

```text
L12: echo "lego already installed at $DEST ($("$DEST" --version 2>/dev/null | head -1))"
L16: case "$(uname -m)" in
L17: x86_64|amd64) ARCH=amd64 ;;
L18: aarch64|arm64) ARCH=arm64 ;;
L19: *) echo "unsupported arch $(uname -m) — install lego manually into $DEST" >&2; exit 1 ;;
L27: case "$(uname -s)" in
L28: Linux) OS=linux ;;
L29: Darwin) OS=darwin ;;
L30: *) echo "unsupported OS $(uname -s) — install lego manually into $DEST" >&2; exit 1 ;;
```

## scripts/lib/gcp-bootstrap.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--depth`, `--ff-only`, `--strip-components`, `--version`

```text
L2: # Runs ON a new GCP node (sent over IAP SSH by netclaw-gcp.py bootstrap). Re-runnable. No secrets involved.
L13: arch=$(uname -m); case "$arch" in x86_64) arch=x64;; aarch64) arch=arm64;; esac
L19: sudo tar -xJf "node-$ver-linux-$arch.tar.xz" -C /usr/local --strip-components=1
L23: if [ -d netclaw/.git ]; then git -C netclaw pull -q --ff-only; else git clone -q --depth 1 https://github.com/automateyournetwork/netclaw.git; fi
L24: echo "READY node=$(node -v) uv=$(uv --version | cut -d' ' -f2) checkout=$HOME/netclaw"
```

## scripts/lib/gcp-menu.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--ack-no-auth`, `--confirm-cost`, `--deployment`, `--https-cidr`, `--max-time`, `--plan-sha256`, `--project`, `--region`, `--topology`

```text
L2: # NetClaw in GCP: TUI step (spec 193 / R09C). Sourced by install.sh; shells out to scripts/netclaw-gcp.py so option names,
L38: local myip; myip="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
L40: local args=(plan --topology "$topo" --project "$project" --https-cidr "$cidr" --ack-no-auth)
L41: for region in "${regions[@]}"; do args+=(--region "$region"); done
L47: "$py" "$gcp" apply --deployment "$dep" --plan-sha256 "$sha" --confirm-cost || return 1
L49: "$py" "$gcp" bootstrap --deployment "$dep"
L51: log_info "Tear down any time: python3 scripts/netclaw-gcp.py teardown --deployment $dep"
```

## scripts/lib/gcp_topology.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--address`, `--allow`, `--auto-allocate-nat-external-ips`, `--boot-disk-size`, `--boot-disk-type`, `--condition`, `--deployment`, `--direction`, `--display-name`, `--enable-logging`, `--enable-private-ip-google-access`, `--https-cidr`, `--image-family`, `--image-project`, `--labels`, `--machine-type`, `--member`, `--metadata`, `--nat-all-subnet-ip-ranges`, `--network`, `--no-address`, `--project`, `--quiet`, `--range`, `--region`, `--role`, `--router`, `--scopes`, `--service-account`, `--shielded-integrity-monitoring`, `--shielded-secure-boot`, `--shielded-vtpm`, `--source-ranges`, `--subnet`, `--subnet-mode`, `--tags`, `--target-tags`, `--zone`

```text
```

## scripts/lib/godaddy-acme-hook.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--accept-tos`, `--dns`, `--domains`, `--email`, `--max-time`

```text
L11: #   lego --dns exec --domains netclaw.automateyournetwork.ca --email you@x --accept-tos run
L32: case "$ACTION" in
L33: present)
L34: curl -s -o /dev/null -w "%{http_code}" --max-time 30 "${hdr[@]}" -X PUT \
L39: cleanup)
L42: curl -s -o /dev/null --max-time 30 "${hdr[@]}" -X DELETE \
L45: *) echo "unknown action $ACTION" >&2; exit 1 ;;
```

## scripts/lib/ha_cluster.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/ha_setup_guard.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`

```text
L46: argparse.ArgumentParser(description=__doc__)
L47: parser.add_argument('--home', required=True)
```

## scripts/lib/human-entry.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/lib/install-steps.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--account`, `--add`, `--apply`, `--args`, `--backups`, `--break-system-packages`, `--check`, `--command`, `--components`, `--config`, `--destination`, `--dns-provider`, `--domain`, `--dry-run`, `--edge`, `--env`, `--env-file`, `--executablePath`, `--force`, `--from`, `--global`, `--headless`, `--help`, `--home`, `--host`, `--ignore-scripts`, `--install-daemon`, `--key-stdin`, `--kibana-url`, `--listen`, `--live`, `--name`, `--no-audit`, `--no-fund`, `--no-pager`, `--no-test`, `--noconfirm`, `--node`, `--omit`, `--output`, `--path`, `--prefix`, `--profile`, `--quiet`, `--region`, `--repo`, `--restore`, `--reverse`, `--rm`, `--runtime`, `--runtime-root`, `--scope`, `--set`, `--show-mode`, `--sidecar`, `--source`, `--space`, `--state-base`, `--target`, `--token-stdin`, `--upstream`, `--user`, `--venv`, `--version`, `--vnc`, `--web`

```text
L37: case "$PKG_MGR:$id" in
L46: *)              out="$out $id" ;;
L55: case "$PKG_MGR" in
L56: apt)    echo "${sp}apt-get update && ${sp}apt-get install -y $pkgs" ;;
L57: dnf)    echo "${sp}dnf install -y $pkgs" ;;
L58: yum)    echo "${sp}yum install -y $pkgs" ;;
L59: pacman) echo "${sp}pacman -S --noconfirm $pkgs" ;;
L60: apk)    echo "${sp}apk add $pkgs" ;;
L61: brew)   echo "brew install $pkgs" ;;
L109: case "$PKG_MGR" in
L110: apt)     node_cmd="curl -fsSL https://deb.nodesource.com/setup_26.x | ${spe}bash - && ${sp}apt-get install -y nodejs" ;;
L111: dnf|yum) node_cmd="curl -fsSL https://rpm.nodesource.com/setup_26.x | ${spe}bash - && ${sp}${PKG_MGR} install -y nodejs" ;;
L112: brew)    node_cmd="brew install node" ;;
L145: if ! python3 "$NETCLAW_DIR/scripts/runtime-policy.py" --runtime "${RUNTIME:-openclaw}" --node "$(node --version)"; then
L149: log_info "Node.js version: $(node --version)"
L156: case " $MISSING_IDS " in
L158: *) MISSING_IDS="$MISSING_IDS npm" ;;
L174: case " ${SELECTED:-} " in
L184: log_info "Component Python: $NETCLAW_PY ($("$NETCLAW_PY" --version 2>&1))"
L243: log_info "Reinstalling Hermes with the mcp extra: uv tool install --force \"hermes-agent[mcp]\""
L244: uv tool install --force "hermes-agent[mcp]" || true
L251: log_warn "Fix: uv tool install --force \"hermes-agent[mcp]\"   (or: pip install 'hermes-agent[mcp]' in Hermes's environment), then re-run the installer."
L270: case ":$PATH:" in
L272: *) export PATH="$HOME/.local/bin:$PATH" ;;
L290: if ! openclaw --version; then
L334: # openclaw's --install-daemon). Best-effort — the agent still
L357: log_info "Reconfigure provider/gateway/channels anytime: openclaw onboard --install-daemon"
L371: OPENCLAW_STATE_DIR="$RUNTIME_HOME" OPENCLAW_CONFIG_PATH="$RUNTIME_CONFIG" openclaw onboard --install-daemon || {
L373: log_warn "You can re-run it later: openclaw onboard --install-daemon"
L379: log_warn "After fixing your PATH, run: openclaw onboard --install-daemon"
L387: # `openclaw onboard --install-daemon` can report success while the gateway
L416: state="$(systemctl --user is-active openclaw-gateway.service 2>/dev/null || true)"
L417: case "$state" in
L418: active)                 break ;;
L419: activating|reloading)   sleep 1 ;;
L420: *)                      break ;;   # inactive/failed/no user bus
L444: if journalctl --user -u openclaw-gateway.service -n 10 --no-pager &> /dev/null; then
L447: journalctl --user -u openclaw-gateway.service -n 10 --no-pager 2>/dev/null | sed 's/^/    /'
L451: echo "    systemctl --user status openclaw-gateway.service"
L452: echo "    journalctl --user -u openclaw-gateway.service -n 50 --no-pager"
L456: echo "    openclaw onboard --install-daemon      # re-run the service install"
L467: openclaw onboard --install-daemon || log_warn "openclaw onboard exited with an error."
L510: python3 "$NETCLAW_DIR/scripts/setup-pyats-runtime.py" --target "$pyats_venv" || return 1
L514: --env-file "$RUNTIME_ENV" --repo "$NETCLAW_DIR" --venv "$pyats_venv" \
L515: --upstream "$PYATS_MCP_DIR/pyats_mcp_server.py" --apply; then
L519: python3 "$NETCLAW_DIR/scripts/setup-pyats-runtime.py" --target "$pyats_venv" --restore || return 1
L537: git -C "$JUNOS_MCP_DIR" pull --quiet 2>/dev/null || true
L547: # Spec 090: netclaw_pip_install handles PEP 668 itself now, so the inline
L548: # --break-system-packages retry is gone -- and stderr is no longer discarded.
L560: # only devices-template.json -- which contains placeholder credentials and a device
L623: log_warn "Fix the error, then retry with: ./scripts/install.sh --add \"markmap\""
L663: python3 "$SCRIPT_DIR/netbox-compat.py" --source "$NETBOX_MCP_DIR" || return 1
L893: log_info "GitHub MCP ready: docker run -i --rm -e GITHUB_PERSONAL_ACCESS_TOKEN ghcr.io/github/github-mcp-server"
L945: log_info "uv found: $(uv --version 2>/dev/null || echo 'version unknown')"
L967: log_info "tshark found: $(tshark --version 2>/dev/null | head -1)"
L1119: # memory, RAG, federation and GAIT stores are never readable from it -- a generic SQL
L1149: # NO upper bound -- Authlib, pygnmi, service-identity, sshsig -- and NetClaw's own
L1150: # federation TLS stack (spec 060) is built on it. Measured by `pip install --dry-run`
L1210: # Builder, which is ENTERPRISE-tier on self-managed -- so the supported path is paywalled
L1218: docker pull --quiet \
L1224: # there -- the registration adds host.docker.internal, so a local cluster is
L1248: # Ubuntu 26.04, and `suricata` needs root to install. Both images are pinned by DIGEST --
L1255: docker pull --quiet zeek/zeek@sha256:eca2b3915d3e067cbb4a904f23f4c4f461ea2b60613ab30f7ee77bbc707c87c7 \
L1257: docker pull --quiet jasonish/suricata@sha256:81468a22f0b685f3d7e0c1646ab4fdb9a67c1b3dfa3357c52b1434dd4f39dc49 \
L1274: if docker run --rm -v "$NSM_RULES:/var/lib/suricata/rules" \
L1276: suricata-update --no-test >/dev/null 2>&1 && [ -s "$NSM_RULES/suricata.rules" ]; then
L1296: # not start at all on a PEP 668 host -- one of the seven found by spec 088.
L1309: # DefenseClaw silently 403s outbound calls to unregistered domains -- this has cost this
L1616: uvx --help &>/dev/null || true
L1652: log_info "  Install: helm install kubeshark kubeshark/kubeshark --set mcp.enabled=true --set mcp.port=8898"
L1677: log_info "nmap already installed: $(nmap --version 2>&1 | head -1)"
L1792: log_info "gtrace MCP ready: $(gtrace --version 2>&1 | head -1) (6 tools: traceroute, mtr, globalping, asn_lookup, geo_lookup, reverse_dns)"
L1927: # `risk token --edge` answering "only a Border can issue enrollment tokens",
L1946: python3 "$NETCLAW_DIR/scripts/install-hermes-hud-agent.py" --home "$RUNTIME_HOME" || return 1
L1973: case "$TUI_CHOICE" in
L1974: 0)
L1978: 1)
L1985: case "$TUI_CHOICE" in
L1986: 0) _stacks=both ;; 1) _stacks=in2n ;; *) _stacks=en2n ;;
L1997: 2)
L2013: echo "  mesh daemon + always-on members durable systemd --user services."
L2032: if declare -f tui_confirm >/dev/null 2>&1 && tui_confirm "Generate + enable durable systemd --user services now?"; then
L2036: log_warn "service enable failed (systemctl --user may be unavailable on this host)"
L2089: log_info "Store the API key with: python3 $PANORAMA_MCP_DIR/keygen.py <username> --host https://<panorama>"
L2436: # ── Step 50c: Install Token Optimization Library (netclaw_tokens)
L2665: --repo "$NETCLAW_DIR" --runtime-root "$NETCLAW_RUNTIME_ROOT" \
L2666: --components "${SUCCESSFUL_COMPONENTS:-}" --output "$generated_config" || return 1
L2674: --source "$generated_config" \
L2675: --repo   "$NETCLAW_DIR" \
L2676: --env    "$RUNTIME_ENV" \
L2677: --config "$RUNTIME_CONFIG" \
L2678: --sidecar "$RUNTIME_HOME/netclaw-mcp-servers.yaml"; then
L2689: --repo "$NETCLAW_DIR" --runtime-root "$NETCLAW_RUNTIME_ROOT" \
L2690: --components "${SUCCESSFUL_COMPONENTS:-}" --output "$generated_config" \
L2691: --config "$RUNTIME_CONFIG" || return 1
L2700: --source "$NETCLAW_DIR/workspace/skills" \
L2701: --destination "$RUNTIME_SKILLS" \
L2702: --backups "$RUNTIME_HOME/skill-deployment-backups" \
L2703: --state-base "$(basename "$RUNTIME_HOME")" || return 1
L2717: case "$link_target" in
L2762: testbed_mode="$(python3 "$NETCLAW_DIR/scripts/configure-testbed.py" --env "$RUNTIME_ENV" --show-mode)" || return 1
L2951: if [ ! -f "$TWILIO_CORE_DIR/package-lock.json" ] || ! npm ci --prefix "$TWILIO_CORE_DIR" --ignore-scripts --no-audit --no-fund; then
L3098: echo "    printf '%s' \"\$CISCO_IQ_KEY\" | scripts/integrations/cisco-iq-enable.sh enable --region <emea|us|apjc> --account <account-id> --key-stdin"
L3115: echo "    bash navigator-install.sh --version 0.3.4"
L3117: echo "    scripts/integrations/navigator-enable.sh diagnose --live"
L3134: echo "    scripts/integrations/holddown-enable.sh diagnose --live"
L3149: echo "    printf '%s' \"\$ELASTIC_KEY\" | scripts/integrations/elastic-enable.sh enable --kibana-url https://<kibana> [--space <id>] --key-stdin"
L3150: echo "    scripts/integrations/elastic-enable.sh diagnose --live    # also: policy-check, rotate, update, disable"
L3214: log_info "  hermes mcp add memory-mcp --command uvx --args '--from,netclaw-memory-mcp,memory-mcp-server' --env MEMORY_DATA_DIR=$MEMORY_DATA_DIR"
L3216: log_info "  openclaw mcp set memory-mcp '{\"command\":\"uvx\",\"args\":[\"--from\",\"netclaw-memory-mcp\",\"memory-mcp-server\"],\"env\":{\"MEMORY_DATA_DIR\":\"$MEMORY_DATA_DIR\"}}'"
L3276: log_info "Ollama found: $(ollama --version 2>/dev/null || echo 'version unknown')"
L3370: if ! git -C "$SKETCHFAB_MCP_DIR" apply --reverse --check "$SKETCHFAB_PATCH" 2>/dev/null; then
L3437: echo "  for the WSL2 mirrored-networking check and the --listen fallback."
L3519: install_output="$(npx -y @puppeteer/browsers install chrome@stable --path "$CHROME_DEVTOOLS_CACHE_DIR" 2>&1 | tail -1)"
L3532: HEADLESS_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=true\",\"--executablePath=$CHROME_DEVTOOLS_EXECUTABLE\"]"
L3533: VISIBLE_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=false\",\"--executablePath=$CHROME_DEVTOOLS_EXECUTABLE\"]"
L3535: HEADLESS_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=true\"]"
L3536: VISIBLE_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=false\"]"
L3541: hermes mcp add chrome-devtools-mcp --command npx >/dev/null 2>&1 \
L3543: || log_warn "Could not add chrome-devtools-mcp — add it manually: hermes mcp add chrome-devtools-mcp --command npx"
L3545: log_info "  args: [\"-y\", \"chrome-devtools-mcp@latest\", \"--headless=true\"]"
L3547: log_info "hermes CLI not found — add chrome-devtools-mcp later: hermes mcp add chrome-devtools-mcp --command npx"
L3561: log_info "Sign in once per target site: npx chrome-devtools-mcp@latest --headless=false${CHROME_DEVTOOLS_EXECUTABLE:+ --executablePath=\"$CHROME_DEVTOOLS_EXECUTABLE\"}"
L3579: case "$PKG_MGR" in
L3580: apt)
L3586: dnf|yum)
L3591: pacman)
L3593: sudo pacman -S --noconfirm $COMPUTER_USE_PACKAGES 2>/dev/null || \
L3596: *)
L3617: if openclaw skills install --global computer-use 2>&1 | tail -5; then
L3623: # (0644) -- confirmed live: every action script fails with "Permission
L3630: log_warn "Could not install the computer-use skill automatically — try manually: openclaw skills install --global computer-use"
L3633: log_warn "openclaw CLI not found — install the skill manually once OpenClaw is set up: openclaw skills install --global computer-use"
L3636: # The skill only ships its action scripts (click.sh, screenshot.sh, ...) --
L3648: # and the novnc unit's --listen has no bind address) -- a real exposure
L3652: # pattern, which this doesn't change -- it just makes it mandatory.
L3660: # wrapper the skill's script assumes -- confirmed missing live on
L3663: -e 's|ExecStart=.*novnc_proxy.*|ExecStart=/usr/share/novnc/utils/launch.sh --vnc localhost:5900 --listen 127.0.0.1:6080 --web /usr/share/novnc|' \
L3664: -e 's/--listen 6080\b/--listen 127.0.0.1:6080/' \
L3707: # but install it now so `--domain` works later without a second step).
L3737: log_info "Domain-verified identity (optional): scripts/patch-claw-certs.sh --domain <name> --dns-provider <id>"
L3796: # isolation from nothing. netclaw_pip_install, never bare pip — on a split
L3938: --destination "$NETCLAW_DIR/mcp-servers/k8s-mcp/kubernetes-mcp-server" || return 1
L3995: log_info "  ${QUALYS_VENV:-$QUALYS_MCP_DIR/.venv}/bin/qualys-cli configure --profile default"
L3997: log_info "  scripts/integrations/qualys-admin.sh diagnose    # add --live for a read-only qualys-cli doctor"
L4071: log_info "  docker exec nerdgram1337 nerdgram token create --name netclaw --scope read"
L4072: log_info "  (Node.js: Settings > Tokens). Use --scope read-write only if NetClaw should edit diagrams."
L4096: log_info "Optional free token: printf '%s' \"\$TOKEN\" | scripts/integrations/netapi-enable.sh account --token-stdin"
L4210: npm ci --prefix "$genie_source" --omit=dev --ignore-scripts --no-audit --no-fund || return 1
L4244: python3 "$NETCLAW_DIR/scripts/jev-settings.py" --env-file "$RUNTIME_ENV" setup || return 1
L4246: log_info "Enable and configure Jev: python3 scripts/jev-settings.py --env-file '$RUNTIME_ENV' setup"
L4266: [ "$RUNTIME" = "hermes" ] || { log_error "hermes-hud requires --runtime hermes"; return 1; }
L4269: python3 "$NETCLAW_DIR/scripts/install-hermes-hud-agent.py" --home "$RUNTIME_HOME" || return 1
```

## scripts/lib/make-logo-art.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L8: Usage: python3 scripts/lib/make-logo-art.py [cols] [rows]
L18: COLS = int(sys.argv[1]) if len(sys.argv) > 1 else 76
L19: ROWS = int(sys.argv[2]) if len(sys.argv) > 2 else 20
```

## scripts/lib/mcp_environment.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/migration_artifacts.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/netbox_http.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/pip-helper.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--component`, `--python`, `--root`, `--seed`, `--upgrade`, `--version`

```text
L30: #   netclaw_pip_install <args...>                  # into NETCLAW_PY (default python3)
L31: #   NETCLAW_VENV=/path/to/.venv netclaw_pip_install <args...>   # into that venv
L32: #   netclaw_venv_create /path/to/.venv             # create a venv that actually works
L55: echo "NetClaw requires Python 3.10+ and the selected component's version bounds; unsupported interpreter: $1 ($("$1" --version 2>&1 || true))" >&2
L99: "$py" -m pip install --upgrade 'pip>=23' || return 1
L130: --root "$NETCLAW_DIR" --component "$NETCLAW_INSTALL_COMPONENT" || return 1
L151: if [ ! -x "$target/bin/python" ] || ! "$target/bin/python" -m pip --version >/dev/null 2>&1; then
L165: if ! "$py" -m pip --version >/dev/null 2>&1; then
L167: echo "  Remedy: $py -m ensurepip --upgrade   (or install the matching *-venv package)" >&2
L269: uv venv --seed --python "$base" "$dest" && return 0
```

## scripts/lib/plan-cli.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--emit-plan`, `--explain-plan`, `--plan`, `--validate-plan`

```text
L5: case "${1:-}" in
L6: --emit-plan) operation=emit ;;
L7: --validate-plan) operation=validate ;;
L8: --explain-plan) operation=explain ;;
L9: --plan) operation=apply ;;
L10: *) return 1 ;;
L17: exec python3 "$SCRIPT_DIR/setup-engine.py" "$operation" --plan "$file"
```

## scripts/lib/plan-python.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L10: case "$component" in n2n|hermes-hud|claw-certs) ;; *) exit 2 ;; esac
L19: case "$component" in
L20: n2n)
L25: hermes-hud)
L29: claw-certs)
```

## scripts/lib/plan-special.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--no-audit`, `--no-fund`

```text
L25: case "$component" in
L26: gtrace)
L33: nsm|batfish|packet-buddy|worldlabs-marble)
L36: nmap)
L40: checkpoint)
L43: npm install --no-audit --no-fund
L46: threejs-viz)
L50: npm install --no-audit --no-fund
L53: comfyui-viz)
L56: npm install --no-audit --no-fund
L62: rag-mcp)
L67: aws|ipfabric|elastic|github)
L71: *) exit 2 ;;
```

## scripts/lib/plan-steps.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L10: case "$component" in
L11: pyats) function_name=component_install_pyats ;;
L12: junos) function_name=component_install_junos ;;
L13: arista-cvp) function_name=component_install_arista_cvp ;;
L14: f5) function_name=component_install_f5 ;;
L15: catc) function_name=component_install_catc ;;
L16: aruba-cx) function_name=component_install_aruba_cx ;;
L17: gnmi) function_name=component_install_gnmi ;;
L18: radkit) function_name=component_install_radkit ;;
L19: multivendor-cli) function_name=component_install_multivendor_cli ;;
L20: percepxion) function_name=component_install_percepxion ;;
L21: slc) function_name=component_install_slc ;;
L22: netbox) function_name=component_install_netbox ;;
L23: nautobot) function_name=component_install_nautobot ;;
L24: nautobot-golden-config) function_name=component_install_nautobot_golden_config ;;
L25: nautobot-routing) function_name=component_install_nautobot_routing ;;
L26: infrahub) function_name=component_install_infrahub ;;
L27: infoblox) function_name=component_install_infoblox ;;
L28: aci) function_name=component_install_aci ;;
L29: nso) function_name=component_install_nso ;;
L30: itential) function_name=component_install_itential ;;
L31: meraki) function_name=component_install_meraki ;;
L32: cisco-iq) function_name=component_install_cisco_iq ;;
L33: navigator) function_name=component_install_navigator ;;
L34: analysis) function_name=component_install_analysis ;;
L35: convergence-read) function_name=component_install_convergence_read ;;
L36: result-analysis) function_name=component_install_result_analysis ;;
L37: genie-worlds) function_name=component_install_genie_worlds ;;
L38: redfish) function_name=component_install_redfish ;;
L39: anta) function_name=component_install_anta ;;
L40: sdwan) function_name=component_install_sdwan ;;
L41: prisma-sdwan) function_name=component_install_prisma_sdwan ;;
L42: aap) function_name=component_install_aap ;;
L43: ise) function_name=component_install_ise ;;
L44: fmc) function_name=component_install_fmc ;;
L45: panorama) function_name=component_install_panorama ;;
L46: fortinet) function_name=component_install_fortinet ;;
L47: zscaler) function_name=component_install_zscaler ;;
L48: claroty) function_name=component_install_claroty ;;
L49: nvd-cve) function_name=component_install_nvd_cve ;;
L50: cisco-psirt) function_name=component_install_cisco_psirt ;;
L51: fwrule) function_name=component_install_fwrule ;;
L52: azure) function_name=component_install_azure ;;
L53: gcp) function_name=component_install_gcp ;;
L54: equinix) function_name=component_install_equinix ;;
L55: cloudflare) function_name=component_install_cloudflare ;;
L56: terraform) function_name=component_install_terraform ;;
L57: vault) function_name=component_install_vault ;;
L58: grafana) function_name=component_install_grafana ;;
L59: prometheus) function_name=component_install_prometheus ;;
L60: datadog) function_name=component_install_datadog ;;
L61: splunk) function_name=component_install_splunk ;;
L62: pagerduty) function_name=component_install_pagerduty ;;
L63: te-community) function_name=component_install_te_community ;;
L64: te-official) function_name=component_install_te_official ;;
L65: suzieq) function_name=component_install_suzieq ;;
L66: kubeshark) function_name=component_install_kubeshark ;;
L67: k8s) function_name=component_install_k8s ;;
L68: zabbix) function_name=component_install_zabbix ;;
L69: greynoise-community) function_name=component_install_greynoise_community ;;
L70: threatintel) function_name=component_install_threatintel ;;
L71: bgp-intel) function_name=component_install_bgp_intel ;;
L72: globalping) function_name=component_install_globalping ;;
L73: topolograph) function_name=component_install_topolograph ;;
L74: nerdgram) function_name=component_install_nerdgram ;;
L75: telemetry-receivers) function_name=component_install_telemetry_receivers ;;
L76: auvik) function_name=component_install_auvik ;;
L77: cml) function_name=component_install_cml ;;
L78: gns3) function_name=component_install_gns3 ;;
L79: containerlab) function_name=component_install_containerlab ;;
L80: protocol) function_name=component_install_protocol ;;
L81: peering) function_name=component_install_peering ;;
L82: servicenow) function_name=component_install_servicenow ;;
L83: gitlab) function_name=component_install_gitlab ;;
L84: jenkins) function_name=component_install_jenkins ;;
L85: forward) function_name=component_install_forward ;;
L86: atlassian) function_name=component_install_atlassian ;;
L87: msgraph) function_name=component_install_msgraph ;;
L88: halo) function_name=component_install_halo ;;
L89: markmap) function_name=component_install_markmap ;;
L90: drawio-rfc) function_name=component_install_drawio_rfc ;;
L91: uml) function_name=component_install_uml ;;
L92: subnet-calc) function_name=component_install_subnet_calc ;;
L93: wikipedia) function_name=component_install_wikipedia ;;
L94: devnet-content-search) function_name=component_install_devnet_content_search ;;
L95: blender) function_name=component_install_blender ;;
L96: ue5) function_name=component_install_ue5 ;;
L97: chrome-devtools) function_name=component_install_chrome_devtools ;;
L98: tts) function_name=component_install_tts ;;
L99: tavus-pal) function_name=component_install_tavus_pal ;;
L100: twitter) function_name=component_install_twitter ;;
L101: twilio) function_name=component_install_twilio ;;
L102: zoom-rtms) function_name=component_install_zoom_rtms ;;
L103: gait) function_name=component_install_gait ;;
L104: mempalace) function_name=component_install_mempalace ;;
L105: memory-mcp) function_name=component_install_memory_mcp ;;
L106: document) function_name=component_install_document ;;
L107: ollama) function_name=component_install_ollama ;;
L108: jev) function_name=component_install_jev ;;
L109: netconverter) function_name=component_install_netconverter ;;
L110: humanrail) function_name=component_install_humanrail ;;
L111: *) exit 2 ;;
```

## scripts/lib/preflight.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--arch`, `--components`, `--os`, `--python`, `--runtime`

```text
L7: case "$NETCLAW_ARCH" in aarch64) NETCLAW_ARCH=arm64 ;; amd64) NETCLAW_ARCH=x86_64 ;; esac
L42: python3 "$SCRIPT_DIR/installer-preflight.py" --os "$NETCLAW_OS" \
L43: --arch "$NETCLAW_ARCH" --python "$NETCLAW_PY" --components "$SELECTED" --runtime "${RUNTIME:-openclaw}"
```

## scripts/lib/protected_ollama.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/protected_provider.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/protected_pyats.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/protected_role.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/pyats_session.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/pyats_testbeds.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/render_md.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/runtime-install.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--node`, `--npm`, `--prefix`, `--runtime`, `--version`

```text
L6: python3 "$policy" --runtime openclaw --node "$(node --version)" || return 1
L7: npm_options="$(python3 "$policy" --npm "$(npm --version)")" || return 1
L15: log_info "npm's global prefix is not writable; installing OpenClaw with --prefix $prefix"
L16: npm_args+=(--prefix "$prefix")
L20: log_info "For EACCES, use a user-owned Node version manager or npm --prefix \"\$HOME/.local\"."
L25: if ! command -v openclaw >/dev/null 2>&1 || ! openclaw --version; then
```

## scripts/lib/security_overrides.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--override`

```text
```

## scripts/lib/setup-enterprise.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow`, `--answers`, `--border-home`, `--ca-file`, `--client-id`, `--days`, `--display-name`, `--enterprise`, `--help`, `--home`, `--id`, `--issuer`, `--key-id`, `--kind`, `--label`, `--multi-user`, `--name`, `--origin`, `--private-key-file`, `--role`, `--secret-stdin`, `--team-id`, `--tenant`

```text
L4: # interactive menu and the answers-file mode (`setup.sh --enterprise --answers FILE`) share one path.
L40: out="$(_ent steps --kind "$kind" --origin "$origin" --id "$pid")"
L50: case "$kind" in
L51: entra) prompt tenant "Directory (tenant) ID";
L53: google) prompt allow "Allowed Google Workspace domains, comma separated" "" ;;
L54: github) prompt allow "Allowed GitHub organization ids (numeric), comma separated" "" ;;
L55: oidc) prompt issuer "Issuer URL (https://…)"; prompt allow "Allowed groups, comma separated" ""
L65: local args=(add-provider --home "$home" --kind "$kind" --id "$pid" --label "$label" --client-id "$client")
L66: [ -n "$issuer" ] && args+=(--issuer "$issuer")
L67: [ -n "$tenant" ] && args+=(--tenant "$tenant")
L68: [ -n "$cafile" ] && args+=(--ca-file "$cafile")
L69: [ -n "$allow_json" ] && args+=(--allow "$allow_json")
L74: out="$(_ent "${args[@]}" --key-id "$keyid" --team-id "$teamid" --private-key-file "$keyfile")"
L77: out="$(printf '%s' "$secret" | _ent "${args[@]}" --secret-stdin)"
L93: case "$TUI_CHOICE" in
L94: 0) skip "Multi-user (single-user kept)"; return 0 ;;
L95: 2) echo ""
L97: echo -e "    ${CYAN}python3 -I -B $SCRIPT_DIR/protected-enroll.py --help${NC}"
L98: "$ENTERPRISE_PY" -B "$SCRIPT_DIR/netclaw-upgrade.py" --home "$RUNTIME_HOME" record --role member >/dev/null 2>&1 || true
L105: out="$(_ent provision-border --home "$home" --origin "$origin")"
L118: if "$ENTERPRISE_PY" -B "$SCRIPT_DIR/protected-owner.py" --home "$home" bootstrap-local \
L119: --name "$name" --display-name "$display"; then
L128: if "$ENTERPRISE_PY" -B "$SCRIPT_DIR/retention-config.py" write --home "$home" --days "$days" >/dev/null; then
L134: out="$(_ent hud-config --home "$home")"
L142: "$ENTERPRISE_PY" -B "$SCRIPT_DIR/netclaw-upgrade.py" --home "$RUNTIME_HOME" record --role border \
L143: --multi-user --border-home "$home" >/dev/null 2>&1 || true
L146: _ent summary --home "$home" | "$ENTERPRISE_PY" -c '
```

## scripts/lib/setup_advisor.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_border_health.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_certificate_material.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_certificates.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--record`

```text
```

## scripts/lib/setup_channels.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--channel`, `--json`, `--message`, `--target`, `--to`

```text
```

## scripts/lib/setup_cleanup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_cleanup_services.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`, `--no-pager`, `--property`, `--role`, `--user`

```text
```

## scripts/lib/setup_cli.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L190: if len(sys.argv)!=2:raise Invalid('destination_required')
L191: destination=Path(sys.argv[1]).absolute()
```

## scripts/lib/setup_comms.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--no-build-isolation`, `--only-binary`, `--python`, `--require-hashes`

```text
```

## scripts/lib/setup_comms_discovery.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L308: if len(sys.argv)!=6 or sys.argv[1]!='watch' or not sys.argv[5].isdigit():raise ValueError()
L309: watch_discovery(Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4]),int(sys.argv[5]))
```

## scripts/lib/setup_comms_evidence.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_comms_hermes.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_comms_hermes_native.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--ignore-scripts`, `--no-audit`, `--no-fund`, `--node`, `--offline`, `--omit`, `--runtime`, `--version`

```text
```

## scripts/lib/setup_comms_openclaw.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--depth`, `--detach`, `--frozen-lockfile`, `--ignore-scripts`, `--no-audit`, `--no-fund`, `--pm-on-fail`, `--pnpm`, `--source`

```text
```

## scripts/lib/setup_comms_openclaw_config.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_comms_services.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--channel`, `--json`, `--timeout`

```text
L366: if len(sys.argv)!=4 or sys.argv[1]!='hermes-status' or not sys.argv[2].isdigit():raise ValueError()
L367: result=_native_hermes_status(int(sys.argv[2]),sys.argv[3])
```

## scripts/lib/setup_comms_tools.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--ignore-scripts`, `--managed-python`, `--no-audit`, `--no-fund`, `--only-binary`, `--python`, `--require-hashes`

```text
L62: for line in open(sys.argv[1]):
L65: if sys.argv[2]=='zoom-rtms':
```

## scripts/lib/setup_comms_twilio.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_components.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--offline`, `--omit`, `--server`, `--version`

```text
```

## scripts/lib/setup_deploy.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cached`, `--exclude-standard`, `--others`

```text
```

## scripts/lib/setup_discovery.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_effects.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_engine.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_enrollment.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`, `--role`

```text
```

## scripts/lib/setup_generated.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--server`

```text
```

## scripts/lib/setup_harness.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--dep-overrides`, `--detach`, `--eval`, `--global`, `--home`, `--input-type`, `--managed-python`, `--no-audit`, `--no-checkout`, `--no-fund`, `--no-security-overrides`, `--node`, `--offline`, `--omit`, `--porcelain`, `--prefix`, `--python`, `--runtime`, `--untracked-files`, `--version`

```text
```

## scripts/lib/setup_live.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_member_health.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_member_start.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`, `--no-pager`, `--property`, `--role`, `--user`

```text
```

## scripts/lib/setup_native.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--child`

```text
L172: if len(sys.argv)<5 or sys.argv[1]!='--child' or sys.argv[3]!='--':raise SystemExit(2)
L174: for value in filter(None,sys.argv[2].split(',')):os.set_inheritable(int(value),True)
L175: os.execvpe(sys.argv[4],sys.argv[4:],os.environ)
```

## scripts/lib/setup_observation.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--cached`, `--exclude-standard`, `--full-tree`, `--get`, `--others`, `--show-toplevel`, `--stage`, `--verify`

```text
```

## scripts/lib/setup_plan.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_process.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_registration.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_report.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_risk.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--external-supervisor`, `--home`, `--no-pager`, `--property`, `--record`, `--role`, `--user`

```text
```

## scripts/lib/setup_schema.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_secrets.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_service_binding.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_special.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--version`

```text
```

## scripts/lib/setup_state.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_systemd.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`, `--no-pager`, `--timeout`, `--user`

```text
```

## scripts/lib/setup_transport.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/setup_verify.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`

```text
```

## scripts/lib/skill_limits.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/lib/sso-client.test.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--installation`, `--origin`

```text
```

## scripts/lib/sso-device.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/lib/sso-device.test.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## scripts/lib/sso-session-store.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L11: record = Path(sys.argv[1])
```

## scripts/lib/tui.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L21: # ANSI half-block rendering of netclaw.jpg — the lobster with its CCIE badge
L23: # lib/make-logo-art.py into lib/netclaw-logo.ans; shown on 256-color
L54: case "$rest" in
L59: *)    echo esc ;;
L62: case "$k" in
L65: k|K)     echo up ;;
L66: j|J)     echo down ;;
L67: a|A)     echo all ;;
L68: n|N)     echo none ;;
L69: q|Q)     echo quit ;;
L70: *)       echo "$k" ;;
L129: case "$key" in
L130: up)    cur=$(( (cur + total - 1) % total )) ;;
L131: down)  cur=$(( (cur + 1) % total )) ;;
L132: enter) TUI_CHOICE=$cur; printf '\033[?25h'; echo ""; return 0 ;;
L133: quit|esc) printf '\033[?25h'; echo ""; return 1 ;;
L200: case "$key" in
L201: up)
L205: down)
L209: space)
L211: all)
L213: none)
L215: enter)
L222: quit|esc)
```

## scripts/mcp-call.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--component`, `--list-tools`

```text
L4: Usage:
L106: if len(sys.argv) > 2 and sys.argv[1] == '--component':
L107: component = sys.argv.pop(2)
L108: sys.argv.pop(1)
L109: sys.argv.insert(1, component)
L110: if len(sys.argv) < 3:
L111: print(f"Usage: {sys.argv[0]} <server-command> <tool-name> [arguments-json]", file=sys.stderr)
L114: server_cmd = sys.argv[1]
L115: tool_name = sys.argv[2]
L117: if len(sys.argv) > 3:
L119: args_json = json.loads(sys.argv[3])
```

## scripts/mcp-probe.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/dev/measure-turn-latency.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`, `--no-pager`, `--phone-sample-size`, `--since`, `--user`

```text
L143: argparse.ArgumentParser(description=__doc__)
L144: parser.add_argument("--phone-sample-size", type=int, default=20,
                         help="Number of recent phone-originated turns to sample (default 20, "
                              "matching the spec's original sample)")
L147: parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
L17: Usage:
```

## scripts/integrations/memory-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--from`, `--help`, `--quiet`

```text
L4: # Usage: ./scripts/integrations/memory-enable.sh
L36: uv pip install -e . --quiet 2>/dev/null || {
L51: "args": ["--from", "netclaw-memory-mcp", "memory-mcp-server"],
L69: echo "To test: uvx --from netclaw-memory-mcp memory-mcp-server --help"
```

## scripts/mempalace-stdio.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L19: os.execv(python, [python, '-m', 'mempalace.mcp_server', *sys.argv[1:]])
```

## scripts/migrations/migrate-change-gates.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--env-file`, `--restore`

```text
L48: argparse.ArgumentParser(description=__doc__)
L48: p.add_argument('--env-file',default=str(Path.home()/'.openclaw/.env'))
L49: p.add_argument('--apply',action='store_true')
L49: p.add_argument('--restore',action='store_true')
```

## scripts/migrations/migrate-hud-access.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--api-port`, `--connect`, `--ssh-target`, `--ui-port`

```text
L32: argparse.ArgumentParser(description=__doc__)
L33: p.add_argument('--ssh-target', required=True, type=ssh_target)
L34: p.add_argument('--ui-port', type=tcp_port, default=3000, help='same local/remote HUD_UI_PORT (default 3000)')
L35: p.add_argument('--api-port', type=tcp_port, default=3001, help='same local/remote HUD_PORT (default 3001)')
L36: p.add_argument('--connect', action='store_true', help='open the tunnel; otherwise preview only')
```

## scripts/migrations/migrate-in2n-transport.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--bind`, `--ca-file`, `--cert`, `--env-file`, `--key`, `--restore`

```text
L53: argparse.ArgumentParser(description=__doc__)
L54: p.add_argument('--env-file',default=str(Path.home()/'.openclaw/.env'))
L55: p.add_argument('--bind',default='127.0.0.1')
L55: p.add_argument('--cert')
L55: p.add_argument('--key')
L55: p.add_argument('--ca-file')
L56: p.add_argument('--apply',action='store_true')
L56: p.add_argument('--restore',action='store_true')
```

## scripts/migrations/migrate-integration-tls.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--ca-bundle`, `--env-file`, `--lab-insecure`, `--restore`, `--service`

```text
L46: argparse.ArgumentParser(description=__doc__)
L47: p.add_argument('--env-file',default=str(Path.home()/'.openclaw/.env'))
L48: p.add_argument('--service',choices=('redfish','nautobot','anta'),default='redfish')
L49: p.add_argument('--ca-bundle')
L49: p.add_argument('--lab-insecure',action='store_true')
L50: p.add_argument('--apply',action='store_true')
L50: p.add_argument('--restore',action='store_true')
```

## scripts/migrations/migrate-local-file-permissions.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--journal`, `--path`, `--restore`

```text
L76: argparse.ArgumentParser(description=__doc__)
L77: parser.add_argument('--path', action='append', help='Override default target set; may repeat')
L78: parser.add_argument('--journal', default=str(home / 'local-permissions-backup.json'))
L79: parser.add_argument('--apply', action='store_true')
L80: parser.add_argument('--restore', action='store_true')
```

## scripts/migrations/migrate-pyats-http.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--env-file`, `--repo`, `--restore`, `--upstream`, `--venv`

```text
L53: argparse.ArgumentParser(description=__doc__)
L54: ap.add_argument('--env-file',default=str(Path.home()/'.openclaw/.env'))
L55: ap.add_argument('--repo',default=str(Path(__file__).resolve().parents[1]))
L56: ap.add_argument('--venv',default=str(Path.home()/'.openclaw/pyats-venv'))
L57: ap.add_argument('--upstream',help='Explicit verified managed server script; legacy repo path remains the default')
L58: ap.add_argument('--apply',action='store_true')
L58: ap.add_argument('--restore',action='store_true')
```

## scripts/migrations/migrate-ssh-trust.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--env-file`, `--known-hosts`, `--restore`

```text
L55: argparse.ArgumentParser(description=__doc__)
L56: parser.add_argument('--env-file', default=str(Path.home() / '.openclaw/.env'))
L57: parser.add_argument('--known-hosts')
L58: parser.add_argument('--apply', action='store_true')
L59: parser.add_argument('--restore', action='store_true')
```

## scripts/migrations/migrate-tls-registration.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--config`, `--repo`, `--restore`

```text
L63: argparse.ArgumentParser(description=__doc__)
L64: parser.add_argument('--config', default=str(Path.home() / '.openclaw/openclaw.json'))
L65: parser.add_argument('--repo', default=str(Path(__file__).resolve().parent.parent))
L66: parser.add_argument('--apply', action='store_true')
L67: parser.add_argument('--restore', action='store_true')
```

## scripts/migrations/migrate-voice-auth.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--env-file`, `--public-url`, `--restore`

```text
L148: argparse.ArgumentParser(description=__doc__)
L149: parser.add_argument('--env-file', default='.env')
L150: parser.add_argument('--public-url')
L151: parser.add_argument('--apply', action='store_true')
L152: parser.add_argument('--restore', action='store_true')
```

## scripts/migrations/migrate-zoom-auth.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--env-file`, `--restore`

```text
L43: argparse.ArgumentParser(description=__doc__)
L43: p.add_argument('--env-file',default=str(Path.home()/'.openclaw/.env'))
L44: p.add_argument('--apply',action='store_true')
L44: p.add_argument('--restore',action='store_true')
```

## scripts/migration-rehearsal.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--input`, `--root`, `--run`

```text
L12: argparse.ArgumentParser(description=__doc__)
L13: parser.add_argument('--root',required=True,type=Path)
L13: parser.add_argument('--run',required=True)
L14: parser.add_subparsers(dest='action',required=True)
L17: sub.add_parser('report')
L16: sub.add_parser(operation)
L16: item.add_argument('--input',required=True,type=Path)
```

## scripts/dev/mobile-release-archive.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--upload-app`

```text
L4: # Produces an App Store Connect-ready .ipa from mobile/netclaw-mobile's
L7: # Usage: ./scripts/dev/mobile-release-archive.sh
L12: #   - mobile/netclaw-mobile/ExportOptions.plist's teamID filled in
L31: # Apple Developer Program under the SAME team ID (A49777FMJG) -- common for
L59: # Sensitive Notifications -- specs 111/114) and the widget extension target
L70: echo -e "${YELLOW}Next:${NC} upload via Transporter or 'xcrun altool --upload-app', then complete"
```

## scripts/enterprise/named-audit-witness.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--audience`, `--checkpoint`, `--gait-dir`, `--output`, `--witness-certificate`, `--witness-key`

```text
L15: argparse.ArgumentParser(description=__doc__)
L16: parser.add_argument('--gait-dir', type=Path, required=True, help='Verified copy of the installation or HA GAIT repository')
L17: parser.add_argument('--audience', required=True, help='JSON [installation,generation] or {cluster_id,generation}')
L18: parser.add_subparsers(dest='action', required=True)
L19: commands.add_parser('seal')
L20: seal.add_argument('--witness-key', required=True, type=Path)
L21: seal.add_argument('--output', required=True, type=Path)
L22: commands.add_parser('verify')
L23: verify.add_argument('--witness-certificate', required=True, type=Path)
L24: verify.add_argument('--checkpoint', required=True, type=Path)
```

## scripts/named-device-tool-broker.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/integrations/navigator-enable.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/integrations/navigator_enable.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--approvals`, `--bootstrap`, `--command`, `--dry-run`, `--hermes-profile`, `--home`, `--live`, `--no-restart`, `--profile`, `--timeout`, `--tools-file`

```text
L354: argparse.ArgumentParser(prog="navigator-enable.sh", description=__doc__.split("\n\n")[0])
L355: ap.add_subparsers(dest="cmd", required=True)
L356: sub.add_parser("enable", help="register navigator-mcp in the runtime openclaw.json")
L357: e.add_argument("--command", help="absolute path of navigator-mcp (default: on PATH or ~/navigator/.venv/bin)")
L358: e.add_argument("--bootstrap", help="NAVIGATOR settings file (default ~/.config/navigator/navigator.yml)")
L359: e.add_argument("--home", help="runtime home (default $OPENCLAW_HOME or ~/.openclaw)")
L360: e.add_argument("--dry-run", action="store_true")
L361: sub.add_parser("hermes", help="run navigator-setup connect hermes for a Hermes profile")
L362: h.add_argument("--profile", required=True, help="the NetClaw chat profile")
L363: h.add_argument("--approvals", help="the separate approval bot profile (made if missing)")
L364: h.add_argument("--no-restart", action="store_true")
L365: h.add_argument("--dry-run", action="store_true")
L376: sub.add_parser("disable", help="remove the registration")
L377: d.add_argument("--home")
L367: sub.add_parser(name)
L368: s.add_argument("--home")
L369: s.add_argument("--hermes-profile", help="also check this Hermes chat profile")
L370: s.add_argument("--approvals", help="also check this approval profile")
L372: s.add_argument("--live", action="store_true", help="start the server and check tools/list")
L373: s.add_argument("--command", help="navigator-mcp to start when it is not registered")
L374: s.add_argument("--tools-file", help=argparse.SUPPRESS)
L375: s.add_argument("--timeout", type=float, default=60.0)
```

## scripts/netbox-compat.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--source`

```text
L31: argparse.ArgumentParser(description=__doc__)
L32: parser.add_argument('--source', required=True)
```

## scripts/netclaw

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow-dangerous-tools`, `--border-endpoint`, `--break-system-packages`, `--edge`, `--get`, `--help`, `--hot`, `--max-time`, `--risk`, `--since`, `--spec`, `--specs-only`, `--staging`, `--systemd`, `--tui`, `--user`, `--watch`

```text
L2: # netclaw — top-level NetClaw command.
L4: #   netclaw                 interactive menu (TUI launcher, installer, peering)
L5: #   netclaw sso --help      named sign-in and account linking on a Border
L6: #   netclaw tui             open the NetClaw chat TUI (openclaw tui)
L7: #   netclaw install [...]   run the component installer (flags pass through)
L8: #   netclaw peering [status|bgp|n2n|ngrok]    protocol peering status (non-interactive)
L9: #   netclaw peering up|down                   start/stop daemon + ngrok together
L10: #   netclaw peering announce                  print an endpoint message to relay to peers
L11: #   netclaw chats [id]       list N2N chat sessions, or tail one
L12: #   netclaw chats --watch    live-watch for new sessions/lines (Ctrl+C to stop)
L13: #   netclaw link            (re)create the ~/.local/bin/netclaw symlink
L16: #   netclaw risk enroll-mobile [device-label]     one command: checks, promotes to
L18: #   netclaw risk role border <risk-name> [in2n]   promote standalone → Border
L19: #   netclaw risk edge-check                       preflight every precondition
L20: #   netclaw risk token --edge <device-label>       mint the single-use QR
L21: #   See mobile/netclaw-mobile/MOBILE-ONBOARDING.md for the full procedure.
L51: RUNTIME_CMD="hermes"; RUNTIME_TUI=(hermes --tui)
L71: api_get() { daemon_curl --max-time 3 "$BGP_API$1" 2>/dev/null || true; }
L79: daemon_curl --max-time 30 -H 'Content-Type: application/json' -d "$body" "$BGP_API$1" 2>/dev/null || true
L81: # `netclaw daemon-api METHOD PATH [JSON]`: the supported replacement for raw curl.
L84: case "$method" in GET|POST|DELETE) ;; *) echo "Usage: netclaw daemon-api GET|POST|DELETE /path [json]"; return 1 ;; esac
L85: case "$route" in /*) ;; *) echo "Path must start with /"; return 1 ;; esac
L87: daemon_curl --max-time 30 -X "$method" -H 'Content-Type: application/json' -d "$body" "$BGP_API$route"
L89: daemon_curl --max-time 30 -X "$method" "$BGP_API$route"
L100: # and looking at only the first file made `netclaw risk token --edge` fail with
L106: v="$(python3 "$NETCLAW_ROOT/scripts/write-env.py" --get "$f" "$1")" || return 1
L117: # 2026-08-19: `netclaw risk role border` succeeds (POST 200, `risk status`
L126: printf '%s' "$val" | python3 "$NETCLAW_ROOT/scripts/write-env.py" --systemd "$f" "$key"
L400: echo -e "  ${T_DIM}--- $(basename "$f" .txt) ---${T_NC}"
L425: case " ${days[*]-} " in *" $d "*) ;; *) days+=("$d") ;; esac
L438: case "$TUI_CHOICE" in
L439: 0) chats_watch; continue ;;
L440: 1) chat_tail "${CHAT_FILES[0]}"; continue ;;
L522: risk_add() {  # risk_add <profile|custom> <name> [csv-skills] | risk_add spec <member-spec.json> [--allow-dangerous-tools]
L525: [ -n "$name" ] || { echo "usage: netclaw risk add <profile|custom> <name> [skill,skill] | spec <member-spec.json> [--allow-dangerous-tools]"; return 1; }
L546: risk_add_spec() {  # risk_add_spec <member-spec.json> [--allow-dangerous-tools] (spec 184)
L549: # built-in tools are refused unless the operator passes --allow-dangerous-tools,
L552: [ -n "$file" ] || { echo "usage: netclaw risk add spec <member-spec.json> [--allow-dangerous-tools]"; return 1; }
L553: case "$optin" in ""|--allow-dangerous-tools) ;; *) echo "usage: netclaw risk add spec <member-spec.json> [--allow-dangerous-tools]"; return 1;; esac
L572: print("    stage its least-privilege .env (prints the exact in2n-member-home.py --spec command):")
L573: # --hot "" stages it on-demand explicitly: without it in2n-migrate.py would apply its
L576: "--risk", risk, "--spec", spec, "--specs-only", *optin,
L577: "--staging", root + "/migration-staging/" + risk,
L578: "--border-endpoint", endpoint, "--hot", "")))
L604: case "$role" in
L605: standalone|border|member) ;;
L606: *) echo "usage: netclaw risk role <standalone|border|member> [risk-name] [stacks]"
L630: case "$stacks" in
L631: in2n|both) ;;
L632: *) echo "  note: enabled_stacks='$stacks' does not include in2n —"
L649: print("    check:  systemctl --user status netclaw-mesh.service")
L665: echo "      systemctl --user restart netclaw-mesh.service"
L685: echo "                systemctl --user status netclaw-mesh.service"
L700: case "$stacks" in
L701: in2n|both) echo "  ✓ stack     : $stacks (in2n enabled)" ;;
L702: *) echo "  ✗ stack     : ${stacks:--} — the edge listener needs in2n"
L735: echo "                $mesh_py -m pip install --break-system-packages$missing"
L752: case "$lstate" in
L753: listening) echo "  ✓ listener  : bound" ;;
L755: *)         echo "  ✗ listener  : $lstate${lerr:+ — $lerr}"
L776: echo "                journalctl --user -u netclaw-mesh.service --since '2 min ago' | grep -i Edge"
L797: wan="$(curl -s --max-time 5 https://api.ipify.org 2>/dev/null || true)"
L812: echo "      $(basename "$0") risk token --edge <device-label>"
L815: echo "      systemctl --user restart netclaw-mesh.service"
L877: # (edge-check -> role border -> restart -> edge-check -> token --edge),
L889: # abort the WHOLE netclaw invocation right here, silently swallowed
L916: if systemctl --user restart netclaw-mesh.service 2>/dev/null; then
L920: echo "      systemctl --user restart netclaw-mesh.service"
L960: case "$TUI_CHOICE" in
L961: 0) risk_overview; pause ;;
L962: 1) risk_members; pause ;;
L963: 2) risk_health; pause ;;
L964: 3) risk_token; pause ;;
L965: 4) risk_edge_token; pause ;;
L966: 5) risk_edge_check; pause ;;
L967: 6) return 0 ;;
L986: case "$TUI_CHOICE" in
L987: 0) peering_overview; pause ;;
L988: 1) peering_bgp; pause ;;
L989: 2) peering_n2n; pause ;;
L990: 3) peering_ngrok; pause ;;
L991: 4) chats_menu ;;
L992: 5) peering_start_all; pause ;;
L993: 6) peering_stop_all; pause ;;
L994: 7) peer_announce; pause ;;
L995: 8) return 0 ;;
L1014: case "$TUI_CHOICE" in
L1015: 0) exec "${RUNTIME_TUI[@]}" ;;
L1016: 1) exec "$NETCLAW_ROOT/scripts/install.sh" ;;
L1017: 2) peering_menu ;;
L1018: 3) risk_menu ;;
L1019: 4) exit 0 ;;
L1032: case "${1:-}" in
L1034: tui)       exec "${RUNTIME_TUI[@]}" ;;
L1035: install)   shift; exec "$NETCLAW_ROOT/scripts/install.sh" "$@" ;;
L1036: peering)
L1037: case "${2:-status}" in
L1038: status)   peering_overview ;;
L1039: bgp)      peering_bgp ;;
L1040: n2n)      peering_n2n ;;
L1041: ngrok)    if [ "$#" -gt 2 ]; then shift 2; ngrok_control "$@"; else peering_ngrok; fi ;;
L1042: transport) shift 2; ngrok_control "$@" ;;
L1043: up)       peering_start_all ;;
L1044: down)     peering_stop_all ;;
L1045: announce) peer_announce ;;
L1046: *)        echo "Usage: netclaw peering [status|bgp|n2n|ngrok|transport|up|down|announce]"; exit 1 ;;
L1048: risk)
L1049: case "${2:-status}" in
L1050: status)   risk_overview ;;
L1051: members)  risk_members ;;
L1052: health)   risk_health ;;
L1053: add)      risk_add "${3:-}" "${4:-}" "${5:-}" ;;
L1054: remove)   risk_remove "${3:-}" ;;
L1055: role)     risk_role "${3:-}" "${4:-}" "${5:-}" ;;
L1056: edge-check|edge_check|preflight) risk_edge_check ;;
L1057: token)
L1058: if [ "${3:-}" = "--edge" ]; then
L1063: enroll-mobile|enroll_mobile) risk_enroll_mobile "${3:-}" ;;
L1064: route)    risk_route "${3:-}" "${4:-}" ;;
L1065: *)        echo "Usage: netclaw risk [status|members|health|role|edge-check|add|remove|token [--edge]|enroll-mobile [label]|route]"; exit 1 ;;
L1067: chats)
L1068: if [ "${2:-}" = "--watch" ] || [ "${2:-}" = "watch" ]; then
L1080: link)      do_link ;;
L1081: daemon-api) shift; daemon_api "$@" ;;
L1082: help|-h|--help)
L1084: *) echo "Unknown command: $1 (try: netclaw help)"; exit 1 ;;
```

## scripts/netclaw-gcp.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--ack-no-auth`, `--command`, `--condition`, `--confirm-cost`, `--confirm-list-sha256`, `--delete-disks`, `--deployment`, `--enabled`, `--filter`, `--format`, `--https-cidr`, `--member`, `--plan-sha256`, `--project`, `--quiet`, `--region`, `--role`, `--router`, `--topology`, `--tunnel-through-iap`, `--zone`

```text
L368: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L369: ap.add_subparsers(dest="cmd", required=True)
L370: sub.add_parser("topologies")
L371: sub.add_parser("plan")
L372: p.add_argument("--topology", required=True, choices=list(T.TOPOLOGIES))
L373: p.add_argument("--project")
L374: p.add_argument("--region", action="append")
L375: p.add_argument("--deployment")
L376: p.add_argument("--https-cidr", required=True, help="source CIDR allowed to reach HTTPS 443 (0.0.0.0/0 refused)")
L377: p.add_argument("--ack-no-auth", action="store_true")
L378: sub.add_parser("apply")
L379: ap_.add_argument("--deployment", required=True)
L380: ap_.add_argument("--plan-sha256", required=True)
L381: ap_.add_argument("--confirm-cost", action="store_true")
L385: sub.add_parser("ssh")
L386: s.add_argument("--deployment", required=True)
L387: s.add_argument("node")
L388: s.add_argument("command")
L389: sub.add_parser("teardown")
L390: t.add_argument("--deployment", required=True)
L391: t.add_argument("--confirm-list-sha256", default="")
L383: sub.add_parser(name)
L384: s.add_argument("--deployment", required=True)
L393: if a.cmd == "topologies":
```

## scripts/netclaw-secure-start.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--from`, `--mode`, `--name`, `--policy`, `--version`, `--wait`

```text
L5: # Usage:
L6: #   ./scripts/netclaw-secure-start.sh          # Start everything
L7: #   ./scripts/netclaw-secure-start.sh stop     # Stop everything
L8: #   ./scripts/netclaw-secure-start.sh status   # Check status
L146: RUN openclaw --version
L150: openshell sandbox create --name "$SANDBOX_NAME" --from /tmp/netclaw-sandbox > /tmp/sandbox-build.log 2>&1 &
L715: if openshell policy set "$SANDBOX_NAME" --policy /tmp/netclaw-sandbox-policy.yaml --wait 2>&1; then
L1026: echo "    defenseclaw setup guardrail --mode action"
L1038: case "${1:-start}" in
L1039: start)
L1042: stop)
L1045: status)
L1048: *)
L1049: echo "Usage: $0 {start|stop|status}"
```

## scripts/netclaw-upgrade.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--border-home`, `--count`, `--detach`, `--from-commit`, `--from-source`, `--home`, `--is-inside-work-tree`, `--multi-user`, `--porcelain`, `--role`, `--runtime-kind`, `--snapshot`, `--to`, `--to-ref`, `--verify`, `--yes`

```text
L600: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L601: parser.add_argument('--home', default=str(default_home()))
L602: parser.add_subparsers(dest='command', required=True)
L603: sub.add_parser('status')
L612: sub.add_parser('resume')
L613: sub.add_parser('rollback').add_argument('--snapshot')
L614: sub.add_parser('record')
L615: rec.add_argument('--role', choices=('focused', 'border', 'member'))
L616: rec.add_argument('--multi-user', action='store_true')
L617: rec.add_argument('--border-home')
L618: rec.add_argument('--runtime-kind', choices=('openclaw', 'hermes'))
L605: sub.add_parser(name)
L606: cmd.add_argument('--from-source')
L607: cmd.add_argument('--from-commit')
L608: cmd.add_argument('--to', help='the 2.0 checkout (default: this tool\'s checkout)')
L609: cmd.add_argument('--to-ref', help='in place: check out this ref in the checkout first')
L611: cmd.add_argument('--yes', action='store_true')
L613: sub.add_parser('rollback')
L360: 'for home in sys.argv[1:]:\n'
```

## scripts/netconverter-settings.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--digest`, `--discover`, `--env-file`, `--expires-in`

```text
L16: argparse.ArgumentParser(description=__doc__)
L17: parser.add_argument('--env-file',required=True)
L18: parser.add_subparsers(dest='action',required=True)
L19: sub.add_parser('status')
L19: status.add_argument('--discover',action='store_true')
L20: sub.add_parser('review')
L20: review.add_argument('request_id')
L21: sub.add_parser('approve-submission')
L21: approve.add_argument('request_id')
L22: approve.add_argument('--digest',required=True)
L22: approve.add_argument('--expires-in',type=int,default=300)
```

## scripts/ngrok-control.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--address-ref`, `--config`, `--expected-revision`, `--file`, `--host`, `--id`, `--port`, `--reservation-id`

```text
L252: argparse.ArgumentParser(description=__doc__)
L253: parser.add_argument('action', choices=('status','validate','render','unit','start','stop','run',
                                         'register','export','import','address','recover','endpoint'))
L255: parser.add_argument('--file')
L256: parser.add_argument('--id')
L257: parser.add_argument('--host')
L258: parser.add_argument('--port', type=int)
L259: parser.add_argument('--reservation-id')
L260: parser.add_argument('--address-ref')
L261: parser.add_argument('--expected-revision', type=int)
```

## scripts/normalize-mcp-cwd.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--dry-run`, `--repo`

```text
L51: argparse.ArgumentParser()
L52: ap.add_argument("--config", required=True)
L53: ap.add_argument("--repo", required=True)
L54: ap.add_argument("--dry-run", action="store_true")
L20: Usage:
```

## scripts/openclaw-to-hermes-mcp.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`, `--env`, `--repo`, `--sidecar`, `--source`

```text
L178: argparse.ArgumentParser(description=__doc__)
L179: ap.add_argument("--source", required=True, help="path to config/openclaw.json")
L180: ap.add_argument("--repo", required=True, help="NetClaw repo root (for absolute paths)")
L181: ap.add_argument("--env", default="", help="shared .env for ${VAR} resolution")
L182: ap.add_argument("--config", required=True, help="target ~/.hermes/config.yaml")
L183: ap.add_argument("--sidecar", default="", help="fallback file if config.yaml already has mcp_servers")
L23: Usage:
```

## scripts/pal/pal-prepare-agent.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--enable-http`, `--home`

```text
L56: argparse.ArgumentParser(description=__doc__)
L57: parser.add_argument("--home",type=Path,default=Path(os.environ.get("OPENCLAW_HOME",str(Path.home()/".openclaw"))))
L58: parser.add_argument("--apply",action="store_true")
L59: parser.add_argument("--enable-http",action="store_true",help="Also enable the authenticated local chat compatibility endpoint")
```

## scripts/pal/pal-settings.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--face`, `--free-plan-confirmed`

```text
L13: const [command,...args]=process.argv.slice(2);
L19: if(args.length!==3 || args[0]!=='--face' || args[2]!=='--free-plan-confirmed') throw Error('Usage: provision --face STOCK_ID --free-plan-confirmed. Check account eligibility first; no upgrade is performed.');
L27: } else console.log('Usage: node scripts/pal/pal-settings.mjs status|faces|provision --face STOCK_ID --free-plan-confirmed|verify');
```

## scripts/patch-claw-certs.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--all`, `--dns-provider`, `--domain`, `--enforce`, `--ff-only`, `--max-time`, `--no-legend`, `--noproxy`, `--systemd`, `--type`, `--user`, `--yes`

```text
L4: #   scripts/patch-claw-certs.sh [--domain <name>] [--dns-provider <id>] [--enforce] [--yes]
L20: case "$1" in
L21: --domain) DOMAIN="$2"; shift 2 ;;
L22: --dns-provider) PROVIDER="$2"; shift 2 ;;
L23: --enforce) ENFORCE="enforce"; shift ;;
L24: --yes|-y) ASSUME_YES=1; shift ;;
L25: *) echo "unknown arg: $1" >&2; exit 1 ;;
L31: # --- state counts BEFORE (integrity check) ---
L63: # --- 1. pull the release ---
L66: git -C "$REPO" pull --ff-only || say "WARN: git pull skipped (dirty tree or offline)"
L69: # --- 2. lego (only needed for the domain-verified path) ---
L74: # --- 3. migrate schema + generate credentials (opening the manager runs the
L75: #        additive v3 migration; RiskManager.ensure_risk_ca creates the CA) ---
L99: # --- 4. env: turn on secured channels ---
L100: # IMPORTANT: the systemd --user mesh daemon reads its own EnvironmentFile (feature
L105: ENVF="$(systemctl --user cat netclaw-mesh.service 2>/dev/null \
L111: printf '%s' "$2" | python3 "$REPO/scripts/write-env.py" --systemd "$ENVF" "$1"
L118: # --- 5. restart services in dependency order (feature 057) ---
L119: if command -v systemctl >/dev/null && systemctl --user list-units >/dev/null 2>&1; then
L121: systemctl --user restart openclaw-gateway.service 2>/dev/null || true
L122: systemctl --user restart netclaw-mesh.service 2>/dev/null || true
L123: for u in $(systemctl --user list-units --type=service --all --no-legend 'netclaw-member-*' 2>/dev/null | awk '{print $1}'); do
L124: systemctl --user restart "$u" 2>/dev/null || true
L127: say "no systemd --user manager — restart the daemon manually to apply"
L130: # --- 6. integrity check + posture ---
L147: if [ -n "$daemon_key" ] && curl -s --noproxy '*' --max-time 3 -H @<(printf 'X-NetClaw-Daemon-Key: %s\n' "$daemon_key") http://127.0.0.1:${BGP_API_PORT:-8179}/n2n/certs >/dev/null 2>&1; then
L148: curl -s --noproxy '*' -H @<(printf 'X-NetClaw-Daemon-Key: %s\n' "$daemon_key") http://127.0.0.1:${BGP_API_PORT:-8179}/n2n/certs | python3 -c "import json,sys; d=json.load(sys.stdin); print('  cert_mode:', d.get('cert_mode')); [print('  peer', p['identity'], p.get('trust_model'), p.get('verify_state')) for p in d.get('peers',[])]" 2>/dev/null || true
```

## scripts/peering-launch.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L22: env = environment(sys.argv[1])
L25: os.execve(sys.executable, [sys.executable, sys.argv[2]], env)
```

## scripts/peering-setup.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--get`, `--max-time`

```text
L19: # TTY-aware yes/no (spec 119) -- this file's own ask()/ask_yn() below always
L37: python3 "$SCRIPT_DIR/write-env.py" --get "$OPENCLAW_ENV" "$1"
L59: case "$input" in
L62: *) echo -e "  ${YELLOW}Please answer y or n.${NC}" ;;
L142: daemon_curl --max-time 5 "$BGP_API/status" | python3 -c '
L150: daemon_curl --max-time 5 "$BGP_API/rib" | python3 -c '
L166: case "${1:-}" in
L167: start)  daemon_start;  exit 0 ;;
L168: stop)   daemon_stop;   exit 0 ;;
L169: status) daemon_status; exit 0 ;;
L170: transport) shift; exec python3 "$SCRIPT_DIR/ngrok-control.py" "$@" ;;
L172: *) echo "Usage: $0 [start|stop|status|transport <action>]"; exit 1 ;;
L230: # matches on the ASN in the OPEN alone -- that is not authentication.
L302: # Only worth asking once the mesh daemon is actually up -- an enrollment
L304: # running. Delegates entirely to `netclaw risk enroll-mobile` rather than
L311: # finished -- only this bonus step should stop, not the whole wizard.
```

## scripts/dev/prepare-release.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--bump`, `--check`, `--spec`

```text
L86: argparse.ArgumentParser(description=__doc__)
L88: mode.add_argument("--bump", choices=("major", "minor", "patch"))
L89: mode.add_argument("--check", action="store_true", help="Validate current version, notes and changelog")
L90: parser.add_argument("--spec", help="Number of the completed spec, e.g. 130")
L91: parser.add_argument("--apply", action="store_true", help="Write prepared files (default: preview only)")
```

## scripts/dev/probe-mist-mcp.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--count`

```text
L157: if "--count" in sys.argv:
```

## scripts/protected-enroll.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`, `--packet`, `--token-file`

```text
L150: argparse.ArgumentParser(description=__doc__)
L151: parser.add_argument('--home', required=True)
L152: parser.add_subparsers(dest='action', required=True)
L153: sub.add_parser('enroll')
L154: start.add_argument('--packet', required=True)
L155: start.add_argument('--token-file', required=True)
L156: sub.add_parser('status')
```

## scripts/protected-guard.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--binary`, `--config-sha256`, `--expires-at-ms`, `--home`, `--maximum-calls`, `--model`, `--operation-id`, `--policy-manifest-sha256`, `--policy-source`, `--provider`

```text
L220: argparse.ArgumentParser(description=__doc__)
L221: parser.add_argument('--home',required=True)
L222: parser.add_argument('--binary',default='/usr/local/bin/defenseclaw')
L223: parser.add_argument('--policy-source',default='/opt/defenseclaw')
L224: parser.add_argument('--config-sha256',required=True)
L225: parser.add_argument('--policy-manifest-sha256',required=True)
L226: parser.add_argument('--operation-id',default=os.environ.get('NETCLAW_OPERATION_ID'))
L227: parser.add_argument('--expires-at-ms',type=int,default=os.environ.get('NETCLAW_OPERATION_EXPIRES_MS'))
L228: parser.add_argument('--provider', choices=('anthropic','ollama'), default='anthropic')
L229: parser.add_argument('--model',default=os.environ.get('NETCLAW_OPERATION_MODEL',MODEL))
L230: parser.add_argument('--maximum-calls',type=int,default=os.environ.get('NETCLAW_OPERATION_MAX_PROVIDER_CALLS','2'))
```

## scripts/protected-hermes.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/protected-inference.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/protected-mcp-profile.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--arguments`, `--credential-file`, `--input-schema`, `--kind`, `--origin`, `--output`, `--python`, `--skill`, `--source`

```text
L58: argparse.ArgumentParser(description=__doc__)
L59: parser.add_argument('--kind',choices=sorted(SCRIPT),required=True)
L60: parser.add_argument('--python',required=True)
L61: parser.add_argument('--source',required=True)
L62: parser.add_argument('--skill',required=True)
L63: parser.add_argument('--arguments',required=True,help='Complete non-secret approved tool arguments as JSON')
L64: parser.add_argument('--input-schema',type=Path,required=True,help='JSON inputSchema from actual MCP tools/list')
L65: parser.add_argument('--output',type=Path,required=True)
L66: parser.add_argument('--origin')
L67: parser.add_argument('--credential-file')
```

## scripts/protected-owner.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--admin`, `--admin-password-file`, `--administrator`, `--after`, `--bindings-file`, `--claim-ticket-file`, `--display-name`, `--factor-file`, `--grant-file`, `--home`, `--name`, `--output`, `--password-file`, `--person-id`, `--plan-id`, `--reason`, `--revision`, `--runtime-home`, `--scope`, `--target`, `--template-file`

```text
L27: argparse.ArgumentParser(description=__doc__)
L28: parser.add_argument('--home', '--runtime-home', dest='home')
L29: parser.add_subparsers(dest='command', required=True)
L30: cmds.add_parser('init').add_argument('--display-name',required=True)
L33: cmds.add_parser('bootstrap-local')
L34: bootstrap.add_argument('--name',required=True)
L35: bootstrap.add_argument('--display-name',required=True)
L36: bootstrap.add_argument('--password-file')
L37: bootstrap.add_argument('--claim-ticket-file')
L52: cmds.add_parser('attest-person', help='Record an independently verified human and their credential custody')
L53: person.add_argument('--administrator', required=True)
L54: person.add_argument('--admin-password-file')
L55: person.add_argument('--name', required=True)
L56: person.add_argument('--person-id', required=True, help='Stable organization-issued person UUID shared by all login aliases')
L57: cmds.add_parser('resource-policy', help='Manage scoped resource policy at this trusted Border')
L58: policy.add_argument('action', choices=('seed','read','nominate','accept','remove','restore','replace'))
L59: policy.add_argument('--administrator', required=True)
L60: policy.add_argument('--admin-password-file')
L61: policy.add_argument('--revision', type=int, help='Expected current revision. Initial seed requires 0.')
L62: policy.add_argument('--target', help='Immutable subject UUID for nomination or removal')
L63: policy.add_argument('--bindings-file', type=Path, help='Private JSON array for replace')
L64: cmds.add_parser('resource-catalog', help='Publish or withdraw an inventory-bound change template')
L65: catalog.add_argument('action', choices=('publish','remove'))
L66: catalog.add_argument('--administrator', required=True)
L67: catalog.add_argument('--admin-password-file')
L68: catalog.add_argument('--plan-id', required=True)
L69: catalog.add_argument('--revision', type=int, required=True)
L70: catalog.add_argument('--template-file', type=Path, help='Private JSON template required for publication')
L71: cmds.add_parser('open-recovery')
L72: cmd.add_argument('--name',required=True)
L73: cmd.add_argument('--reason',required=True,help='Incident reference or non-sensitive recovery reason')
L74: cmd.add_argument('--scope',required=True,choices=['restore-admin'])
L75: cmd.add_argument('--factor-file')
L76: cmd.add_argument('--output',required=True,type=Path)
L77: cmds.add_parser('restore-admin')
L78: cmd.add_argument('--name',required=True)
L79: cmd.add_argument('--grant-file')
L80: cmd.add_argument('--password-file')
L32: cmds.add_parser(name)
L39: cmds.add_parser(name)
L40: cmd.add_argument('--administrator', required=True)
L41: cmd.add_argument('--admin-password-file')
L30: cmds.add_parser('init')
L43: cmd.add_argument('--name',required=True)
L45: cmd.add_argument('--display-name',required=True)
L46: cmd.add_argument('--password-file')
L47: cmd.add_argument('--admin', action='store_true')
L49: cmd.add_argument('--output',required=True,type=Path,help='New file in a private directory for the custodian factor')
L51: cmd.add_argument('--after',default=0,type=int)
L116: if cmd == 'init':
L118: elif cmd == 'ticket':
L120: elif cmd == 'revoke':
L122: elif cmd == 'bootstrap-local':
L131: elif cmd == 'open-recovery':
L133: elif cmd == 'restore-admin':
L138: if cmd == 'attest-person':
L140: elif cmd == 'resource-catalog':
L145: elif cmd == 'resource-policy':
L154: elif cmd == 'audit':
L156: elif cmd == 'flush-audit':
L171: field = 'grant' if cmd == 'open-recovery' else 'factor'
```

## scripts/protected-role.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--contract`

```text
L13: argparse.ArgumentParser(description=__doc__)
L14: parser.add_argument('--contract', required=True)
L15: parser.add_argument('action', choices=('validate', 'run'))
```

## scripts/protected-tool-broker.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--approved`, `--endpoint-sha256`, `--logfile`, `--source-manifest`, `--upstream`, `--upstream-sha256`

```text
L22: argparse.ArgumentParser(description=__doc__)
L23: parser.add_argument("--upstream", type=Path, required=True)
L24: parser.add_argument("--upstream-sha256", required=True)
L25: parser.add_argument("--source-manifest", type=Path, required=True)
L26: parser.add_argument("--endpoint-sha256", required=True)
L27: parser.add_argument("--approved", type=Path, required=True)
L28: parser.add_argument("--logfile", type=Path, required=True)
```

## scripts/pyats-managed.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--upstream`

```text
L289: argparse.ArgumentParser(description=__doc__)
L289: parser.add_argument('--upstream',required=True,type=Path)
```

## scripts/pyats-stdio.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--add`, `--serve-session`, `--session-seconds`, `--upstream`

```text
L92: argparse.ArgumentParser(description=__doc__)
L93: parser.add_argument('--serve-session', type=Path, help='Run a foreground, authenticated session; publish a new private descriptor')
L94: parser.add_argument('--session-seconds', type=int, default=14400, help='Foreground session lifetime, at most 8 hours')
```

## scripts/pyats-testbed-session.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--activate`, `--input`, `--runtime-env`

```text
L52: argparse.ArgumentParser(description=__doc__)
L53: parser.add_argument('--input',required=True,type=Path,help='Private reviewed composition JSON envelope')
L54: parser.add_argument('--runtime-env',type=Path,help='Selected installation .env; no values in arguments')
L55: parser.add_argument('--activate',action='store_true',help='Explicitly activate the validated candidate and list devices; no login or probe')
L66: os.execve(str(python),[str(python),str(Path(__file__).resolve()),*sys.argv[1:]],env)
```

## scripts/ha-cloud/r20a-budget.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L10: case "$action" in check|create) ;; *) echo "check or create" >&2; exit 2 ;; esac
```

## scripts/ha-cloud/r20a-cloud-aws.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/ha-cloud/r20a-cloud-azure.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/ha-cloud/r20a-cloud-gcp.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--max-run-duration`

```text
L3: # VMs: e2-medium, labels roadmap=r20a,run-id,expiry, --max-run-duration with DELETE.
```

## scripts/ha-cloud/r20a-cloud.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L10: case "$cloud" in gcp|azure|aws) ;; *) echo "unknown cloud $cloud" >&2; exit 2 ;; esac
```

## scripts/ha-cloud/r20a-run-fini.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--inventory`, `--run`, `--surfaces`

```text
L9: python3 -I "$here/labs/cloud/r20a/teardown.py" --inventory --run "$run" --surfaces gcp,azure,aws,local >/dev/null 2>&1 || ok=$?
L10: [ "$ok" = 0 ] || { echo "refused: teardown has not verified zero for $run (exit $ok); run teardown.py --apply --run $run" >&2; exit 3; }
```

## scripts/ha-cloud/r20a-run-init.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--hours`

```text
L9: run="$(python3 -I "$here/labs/cloud/r20a/campaign.py" init "$window" ${hours:+--hours "$hours"})"
```

## scripts/dev/reconcile-mcp.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--help`, `--json`, `--quiet`, `--refresh`, `--surface`, `--warn-only`

```text
L149: argparse.ArgumentParser(
        description="Reconcile NetClaw's MCP registration surfaces.",
        epilog="Exit 0 = reconciled, 1 = inconsistent, 2 = check could not run.",
    )
L153: parser.add_argument("--surface", action="append", choices=sorted(SURFACES),
                        help="run only this surface (repeatable; default: all)")
L155: parser.add_argument("--warn-only", action="store_true",
                        help="print findings but always exit 0 (never use in CI)")
L157: parser.add_argument("--json", action="store_true", dest="as_json",
                        help="emit machine-readable results")
L159: parser.add_argument("--quiet", action="store_true",
                        help="suppress passing surfaces; print findings only")
```

## scripts/register-all-mcps.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--args`, `--command`, `--dry-run`, `--mcp-dir`, `--skip-scan`

```text
L72: argparse.ArgumentParser(description="Register ALL MCPs with DefenseClaw")
L73: parser.add_argument("--dry-run", action="store_true", help="Show commands without executing")
L74: parser.add_argument("--skip-scan", action="store_true", help="Skip security scan when registering")
L75: parser.add_argument("--mcp-dir", default="mcp-servers", help="MCP servers directory")
L7: Usage:
```

## scripts/dev/register-mcps-with-defenseclaw.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--args`, `--command`, `--dry-run`, `--env`, `--filter`, `--skip-scan`, `--url`

```text
L65: argparse.ArgumentParser(description="Register MCPs with DefenseClaw")
L66: parser.add_argument("--dry-run", action="store_true", help="Show commands without executing")
L67: parser.add_argument("--skip-scan", action="store_true", help="Skip security scan when registering")
L68: parser.add_argument("--filter", help="Only register MCPs matching this prefix")
L7: Usage:
```

## scripts/retention-config.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--audit`, `--audit-directory`, `--audit-export`, `--conversations`, `--days`, `--home`, `--knowledge`, `--memory`

```text
L29: argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
L30: parser.add_argument('action', choices=('show', 'write'))
L31: parser.add_argument('--home', default=os.environ.get('OPENCLAW_STATE_DIR') or str(Path.home() / '.openclaw'))
L32: parser.add_argument('--days', type=int, help='apply to every store unless a per-store value is given')
L35: parser.add_argument('--audit-export', choices=('directory', 'none'), default='directory')
L36: parser.add_argument('--audit-directory')
L34: parser.add_argument(f'--{store}', type=int)
```

## scripts/dev/run-contract-tests.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`, `--list`, `--matrix`, `--prepare`, `--python`, `--strict-capabilities`, `--suite`

```text
L809: argparse.ArgumentParser(description=__doc__)
L811: mode.add_argument("--list", action="store_true", help="list declared suites")
L812: mode.add_argument("--matrix", action="store_true", help="emit a GitHub Actions matrix")
L813: mode.add_argument("--suite", metavar="ID", help="suite id or 'all'")
L814: parser.add_argument("--prepare", action="store_true", help="prepare isolated dependencies before running")
L815: parser.add_argument("--strict-capabilities", action="store_true",
                        help="treat optional live/Docker gaps as exit 2")
L817: parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
L530: code = "import importlib.util,sys; missing=[x for x in sys.argv[1:] if importlib.util.find_spec(x) is None]; print('\\n'.join(missing))"
```

## scripts/runtime-policy.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--allow-scripts`, `--node`, `--npm`, `--runtime`

```text
L37: argparse.ArgumentParser(description=__doc__)
L38: parser.add_argument('--runtime', choices=['openclaw', 'hermes'], default='openclaw')
L39: parser.add_argument('--node')
L40: parser.add_argument('--npm')
```

## scripts/runtime-selection.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--fixture`

```text
L81: if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
L83: if (process.argv[2] === '--fixture') {
```

## scripts/runtime-selection.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--field`

```text
L42: if len(sys.argv) == 3 and sys.argv[1] == '--field': print(value[sys.argv[2]])
```

## scripts/dev/scan-all-mcp-source.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`, `--mcp-dir`, `--output`

```text
L215: argparse.ArgumentParser(description="Static security scan of MCP source code")
L216: parser.add_argument("--output", "-o", help="Output file (default: stdout)")
L217: parser.add_argument("--json", action="store_true", help="Output as JSON")
L218: parser.add_argument("--mcp-dir", default="mcp-servers", help="MCP servers directory")
L7: Usage:
```

## scripts/dev/scan-all-mcps.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L42: echo "---" >> "$OUTPUT"
```

## scripts/dev/scan-mcp-files.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/dev/scan-mcp-source.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`

```text
L41: if result=$(defenseclaw skill scan "$server_dir" --json 2>&1); then
L93: echo "---" >> "$OUTPUT"
```

## scripts/setup-canary.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L96: try:verified=asyncio.run(asyncio.wait_for(canary(sys.argv[1] if len(sys.argv)==2 else 'subnet-calc'),25))
```

## scripts/setup-certificates.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--record`

```text
L15: argparse.ArgumentParser()
L15: parser.add_argument('operation',choices=['generate-private','observe'])
L15: parser.add_argument('--record',type=Path,required=True)
```

## scripts/setup-comms-launch.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L60: if len(sys.argv)!=2:raise Conflict('comms_launcher_arguments')
L61: args,env,cwd=resolve(sys.argv[1])
L64: claim_child(ROOT.parent.parent,sys.argv[1],os.environ.get('NETCLAW_MCP_DISCOVERY_LEASE',''))
```

## scripts/setup-engine.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--advisor-answers`, `--destination`, `--detailed`, `--endpoint`, `--native`, `--plan`, `--provider`, `--run-id`

```text
L21: argparse.ArgumentParser(description=__doc__)
L22: parser.add_argument('operation',choices=['validate','explain','apply','resume','status','verify','report','export','observe-host','observe-source','discover-models','advise','cleanup-preview','cleanup','connections'])
L23: parser.add_argument('--plan',type=Path)
L24: parser.add_argument('--run-id')
L25: parser.add_argument('--destination',type=Path)
L26: parser.add_argument('--detailed',action='store_true')
L27: parser.add_argument('--provider',choices=['ollama','lm-studio'])
L28: parser.add_argument('--endpoint')
L29: parser.add_argument('--advisor-answers',help='Closed non-secret advisory choices; grants no authority.')
L30: parser.add_argument('--native',action='store_true',help='Requires an inherited editor socket; not an approval flag.')
```

## scripts/setup-federation.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--record`

```text
L15: argparse.ArgumentParser()
L15: parser.add_argument('operation',choices=['materialize','observe'])
L15: parser.add_argument('--record',type=Path,required=True)
```

## scripts/setup-gait-runtime.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--component`, `--preview`, `--python`, `--rebuild`, `--restore`, `--root`, `--target`

```text
L107: argparse.ArgumentParser(description=__doc__)
L108: parser.add_argument('--restore', action='store_true')
L109: parser.add_argument('--preview', action='store_true')
L110: parser.add_argument('--rebuild', action='store_true')
L111: parser.add_argument('--target', default=os.environ.get('GAIT_VENV', str(Path.home() / '.openclaw/gait-venv')))
L112: parser.add_argument('--python', default=os.environ.get('NETCLAW_PY', sys.executable))
L78: "import sys, asyncio; sys.path.insert(0, sys.argv[1]); "
```

## scripts/setup-hermes-discovery.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L73: try:ok=len(sys.argv)==2 and discover(sys.argv[1])
```

## scripts/setup-member-start.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`

```text
L10: argparse.ArgumentParser()
L10: parser.add_argument('--home',required=True,type=Path)
```

## scripts/setup-network-check.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L47: if len(sys.argv)>2:raise ValueError()
L48: result=asyncio.run(asyncio.wait_for(check(sys.argv[1] if len(sys.argv)==2 else None),45))
```

## scripts/setup-openclaw-comms-discovery.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`

```text
L54: if len(sys.argv)!=1:raise ValueError('arguments')
```

## scripts/setup-profile.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--template`

```text
L72: argparse.ArgumentParser(description=__doc__)
L73: parser.add_argument('kind', choices=['identity','voice'])
L74: parser.add_argument('path', type=Path)
L75: parser.add_argument('--template', type=Path)
```

## scripts/setup-pyats-runtime.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--detach`, `--no-checkout`, `--preview`, `--python`, `--rebuild`, `--restore`, `--target`

```text
L108: argparse.ArgumentParser(description=__doc__)
L109: parser.add_argument('--target', default=os.environ.get('PYATS_VENV', str(Path.home()/'.openclaw/pyats-venv')))
L110: parser.add_argument('--python', default=os.environ.get('PYATS_PYTHON', '3.12'))
L111: parser.add_argument('--preview', action='store_true')
L112: parser.add_argument('--restore', action='store_true')
L113: parser.add_argument('--rebuild', action='store_true')
```

## scripts/setup-service.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--home`, `--role`, `--runtime`

```text
L17: argparse.ArgumentParser()
L17: parser.add_argument('--home',required=True,type=Path)
L18: parser.add_argument('--role',required=True,choices=['gateway','hud','federation'])
```

## scripts/setup-testbed.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L6: const [file,format]=process.argv.slice(2);
```

## scripts/setup-threatintel.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--depth`, `--detach`, `--ignore-scripts`, `--include`, `--no-audit`, `--no-checkout`, `--no-fund`, `--no-local`, `--porcelain`

```text
L76: argparse.ArgumentParser(description=__doc__)
L77: parser.add_argument("mcp_directory", type=Path)
```

## scripts/setup.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--answers`, `--enterprise`, `--env`, `--home`, `--interactive`, `--list-sources`, `--mode`, `--new`, `--show-mode`, `--show-path`, `--sources`, `--static-path`, `--template`, `--testbed-only`, `--tui`, `--validate`

```text
L33: # Spec 210: `setup.sh --enterprise [--answers FILE]` runs only the NetClaw 2.0 multi-user section.
L37: if [ "${1:-}" = "--enterprise" ]; then
L39: if [ "${2:-}" = "--answers" ]; then
L40: [ -n "${3:-}" ] || { echo "setup.sh --enterprise --answers FILE" >&2; exit 2; }
L45: exec "${NETCLAW_PYTHON:-python3}" -B "$SCRIPT_DIR/enterprise-setup.py" run --answers "$ENTERPRISE_ANSWERS"
L91: # components was installed (per ~/.openclaw/netclaw-components.conf).
L134: if [ "${1:-}" != "--testbed-only" ]; then _import_runtime_env; fi
L160: # the 1.x behaviour for scripted runs; --testbed-only skips the question.
L166: if [ "${1:-}" != "--testbed-only" ]; then
L188: testbed_current="$(python3 "$SCRIPT_DIR/configure-testbed.py" --env "$OPENCLAW_ENV" --show-mode)"
L191: case "$testbed_choice" in
L192: keep) skip "Testbed policy unchanged"; break ;;
L193: static)
L194: testbed_path="$(python3 "$SCRIPT_DIR/configure-testbed.py" --env "$OPENCLAW_ENV" --show-path)"
L196: python3 "$SCRIPT_DIR/configure-testbed.py" --env "$OPENCLAW_ENV" --mode static --static-path "$testbed_path" || continue
L201: dynamic)
L202: python3 "$SCRIPT_DIR/configure-testbed.py" --list-sources
L205: python3 "$SCRIPT_DIR/configure-testbed.py" --mode dynamic --sources "$testbed_sources" --validate || continue
L207: python3 "$SCRIPT_DIR/configure-testbed.py" --env "$OPENCLAW_ENV" --mode dynamic --sources "$testbed_sources"
L213: *) echo "  Choose keep, static or dynamic." ;;
L216: [ "${1:-}" = "--testbed-only" ] && exit 0
L219: python3 "$SCRIPT_DIR/configure-netconverter.py" --env "$OPENCLAW_ENV" --home "$RUNTIME_HOME" --interactive
L246: # --- NetBox ---
L259: # --- Nautobot ---
L285: # --- OpsMill Infrahub ---
L305: # --- Infoblox DDI ---
L320: # --- Itential Automation Platform ---
L337: # --- Juniper JunOS ---
L351: # --- Arista CloudVision ---
L367: # --- ServiceNow ---
L382: # --- Cisco ACI ---
L397: # --- Cisco ISE ---
L412: # --- F5 BIG-IP ---
L431: # --- Catalyst Center ---
L446: # --- NVD CVE ---
L462: # --- Microsoft Graph (Office 365) ---
L486: # --- GitHub ---
L504: # --- Cisco Modeling Labs (CML) ---
L528: # --- Cisco NSO ---
L555: # --- Equinix Fabric + Network Edge ---
L578: # --- AWS Cloud ---
L597: # --- Google Cloud Platform ---
L622: # --- Cisco Meraki ---
L641: # --- Cisco FMC (Secure Firewall) ---
L665: # --- Palo Alto Panorama ---
L680: # --- FortiManager ---
L695: # --- Ansible Automation Platform (AAP) ---
L715: # --- Cisco ThousandEyes ---
L732: # --- Cisco RADKit ---
L751: # --- ContainerLab ---
L779: # --- HumanRail ---
L797: # --- Cisco WebEx ---
L881: --template "$NETCLAW_DIR/config/twilio-voice.json.example"
L980: echo -e "    ${CYAN}hermes chat${NC}              # or: hermes --tui"
L987: echo -e "    ${CYAN}openclaw chat --new${NC}       # Terminal 2"
```

## scripts/sso-client.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: `--anchor`, `--installation`, `--issuer`, `--name`, `--origin`, `--provider`, `--subject`

```text
```

## scripts/systemd/defenseclaw-sidecar-start.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L27: print("usage: defenseclaw-sidecar-start.py /path/to/defenseclaw-gateway", file=sys.stderr)
L51: sys.exit(main(sys.argv))
```

## scripts/team-knowledge-embed.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--serve`

```text
L68: if len(sys.argv) == 3 and sys.argv[1] == '--serve':
L69: sys.exit(serve(Path(sys.argv[2])))
L73: print(json.dumps(encode(Path(sys.argv[1]), value), allow_nan=False))
```

## scripts/dev/test-install-pyats-genie.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--isolated`, `--prefix`, `--upgrade`

```text
```

## scripts/dev/test-prepare-release.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/dev/trace-skill.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`

```text
L47: argparse.ArgumentParser(description=__doc__.split("\n")[0])
L48: parser.add_argument("skill", help="skill directory name under workspace/skills/")
L49: parser.add_argument("--json", action="store_true", dest="as_json")
```

## scripts/integrations/twilio_install.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--template`

```text
L166: printf '%s\0%s\0' "$whitelist_phone" "$whitelist_label" | python3 "$NETCLAW_DIR/scripts/setup-profile.py" voice "$CONFIG_FILE" --template "$NETCLAW_DIR/config/twilio-voice.json.example"
```

## scripts/integrations/twitter_install.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/integrations/twitter_oauth2_setup.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
L8: Usage:
```

## scripts/upgrade-hud.sh

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--apply`, `--check`, `--help`, `--input-type`, `--install-deps`, `--repo`

```text
L9: Usage: scripts/upgrade-hud.sh [--check | --apply] [--install-deps] [--repo PATH]
L10: --check         Check source, prerequisites and installed dependencies (default).
L11: --apply         Regenerate references and build all four HUD entry points.
L12: --install-deps  Run npm ci from the lockfile before building; requires --apply.
L13: --repo PATH     Use another existing NetClaw checkout.
L14: -h, --help      Show this help.
L23: case "$1" in
L24: --check) HUD_UPGRADE_APPLY=false ;;
L25: --apply) HUD_UPGRADE_APPLY=true ;;
L26: --install-deps) HUD_UPGRADE_INSTALL=true ;;
L27: --repo) [[ $# -ge 2 ]] || { echo 'Missing --repo path' >&2; exit 2; }; HUD_UPGRADE_ROOT="$2"; shift ;;
L28: -h|--help) usage; exit 0 ;;
L29: *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
L34: echo '--install-deps requires --apply; check mode never installs packages.' >&2
L55: (cd "$HUD_UPGRADE_UI" && node --input-type=module -e 'await import("vite"); await import("react"); await import("three");') || {
L56: echo 'HUD dependencies unavailable. Review --apply --install-deps.' >&2; exit 1;
L60: echo 'Check complete. No files or services changed. Use --apply to build this checkout.'
```

## scripts/verify-catalog-coverage.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/verify-inventory-counts.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/dev/verify-spec-artifacts.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--specs-dir`, `--warn-only`

```text
L120: argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
L122: ap.add_argument("--warn-only", action="store_true",
                    help="report findings but exit 0")
L124: ap.add_argument("--specs-dir", default=os.path.join(REPO_ROOT, "specs"),
                    help="directory of spec folders (default: <repo>/specs)")
L28: Usage:
```

## scripts/workspace-audit.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--grep`

```text
L46: if len(sys.argv) != 2:
L48: home = Path(sys.argv[1])
```

## scripts/workspace-import.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L220: if (process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url) {
```

## scripts/workspace-runtime/diagnostics.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## scripts/workspace-runtime/native.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--json`, `--local`, `--message-file`, `--session-id`

```text
L108: if cmd == "pwd":
L110: if cmd == "ls":
```

## scripts/workspace-runtime/sandbox.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--bind`, `--cap-drop`, `--chdir`, `--dev`, `--die-with-parent`, `--disable-userns`, `--new-session`, `--proc`, `--ro-bind`, `--tmpfs`, `--unshare-all`, `--unshare-user`

```text
```

## scripts/workspace-runtime/worker.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--config`

```text
L388: argparse.ArgumentParser()
L389: parser.add_argument("--config", required=True)
```

## scripts/write-env.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: `--get`, `--systemd`

```text
L98: systemd = '--systemd' in sys.argv
L100: sys.argv.remove('--systemd')
L101: if sys.argv[1] == '--get':
L102: print(values(Path(sys.argv[2]).read_text()).get(sys.argv[3], ''), end='')
L104: update(sys.argv[1], sys.argv[2], sys.stdin.read(), systemd=systemd)
```

## scripts/zabbix-stdio.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## ui/netclaw-visual/genie_parse.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

## ui/netclaw-visual/package.json

All package.json script commands. Arguments after -- are delegated to the underlying command.

Flags mentioned: `--test`

```text
L1: npm run dev → concurrently "node server.js" "vite"
L1: npm run server → node server.js
L1: npm run build → vite build
L1: npm run preview → vite preview
L1: npm run test → node scripts/run-unit-tests.mjs
L1: npm run test:bundle → npm run build && node scripts/check-canvas-bundle.mjs
L1: npm run test:canvas → node test/run-canvas.mjs
L1: npm run test:terminal → node test/terminal-smoke.mjs
L1: npm run test:testbed → node test/testbed-editor.mjs
L1: npm run test:enrichment → node test/terminal-enrichment.mjs
L1: npm run test:enrichment-layout → node test/enrichment-layout.mjs
L1: npm run test:terminal-selection → node test/terminal-mouse-coordinates.mjs
L1: npm run test:topology → node test/topology.mjs
L1: npm run test:topology-facts → node test/topology-facts.mjs
L1: npm run test:topology-closest → node test/topology-closest.mjs
L1: npm run test:topology-api → node test/topology-api.mjs
L1: npm run test:ssh-policy → node test/terminal-ssh-policy.mjs
L1: npm run test:terminal-local → node test/terminal-local-request.mjs
L1: npm run test:terminal-credentials → node test/terminal-credentials.mjs
L1: npm run test:intent → node test/terminal-intent.mjs
L1: npm run test:intent-execution → node test/terminal-intent-execution.mjs
L1: npm run test:intent-live → node test/terminal-intent-live.mjs
L1: npm run test:intent-live-ui → node test/terminal-intent-live-ui.mjs
L1: npm run test:change-policy → node test/terminal-change-policy.mjs
L1: npm run test:artifacts → node test/artifact-formats.mjs
L1: npm run test:genie → node test/genie-parser.mjs
L1: npm run test:observability → node test/observability.mjs
L1: npm run test:experience → node --test test/testbed-document.mjs test/mcp-configuration.mjs
```

## ui/netclaw-visual/server.js

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
```

## ui/netclaw-visual/src/dashboard/preview-build.mjs

Node entry point; argument/source references only. npm wrapper commands are indexed separately.

Flags mentioned: none

```text
L10: const output = process.argv[2] || '/tmp/netclaw-hud127-preview.html';
```

## ui/netclaw-visual/test/genie_adapter_test.py

Static source declarations; lexical flags may include delegated commands. No execution performed.

Flags mentioned: none

```text
```

