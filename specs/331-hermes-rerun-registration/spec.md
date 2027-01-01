# Feature Specification: Hermes installer re-runs register new servers

**Feature Branch**: `331-hermes-rerun-registration`
**Created**: 2027-01-01
**Status**: Draft
**Input**: [Issue #559](https://github.com/automateyournetwork/netclaw/issues/559), reported by fastrevmd-lab

## User Scenarios & Testing

### User Story 1 - Add a component to an existing Hermes install (Priority: P1)

An operator with a working Hermes install runs `install.sh --runtime hermes --add <component>`. The new MCP server is registered in `config.yaml`. Everything already in that file stays as it was, comments included.

**Why this priority**: today the installer reports the component as installed while Hermes cannot see it, and readiness then reports a failure.

**Independent Test**: translate one server into an empty config, then translate two. The second run adds only the new one.

**Acceptance Scenarios**:

1. **Given** a config with an `mcp_servers` block, **When** the installer generates a server the block lacks, **Then** it is added at the end of that block, at the block's indentation, and every existing byte is kept.
2. **Given** an entry whose definition differs from the generated one, **When** the installer runs, **Then** the entry is unchanged, the generated version goes to the sidecar file, and a warning names the server.
3. **Given** nothing new, **When** the installer runs again, **Then** `config.yaml` is byte-identical.
4. **Given** a block the script cannot safely extend, **When** the installer runs, **Then** `config.yaml` is unchanged and all generated servers go to the sidecar, as today.

### User Story 2 - Readiness works without PyYAML (Priority: P2)

The readiness check reads the Hermes config when the system `python3` has no PyYAML.

**Independent Test**: run readiness with an interpreter that has only ruamel.yaml, and check that the installer selects it.

**Acceptance Scenarios**:

1. **Given** a system `python3` with no PyYAML and Hermes's own interpreter with a YAML library, **When** the installer checks readiness, **Then** each component gets its own result.
2. **Given** a system `python3` with PyYAML, **When** the installer checks readiness, **Then** it uses that interpreter as before.
3. **Given** a config that is not valid YAML, **When** readiness runs, **Then** it reports that it could not inspect the configuration, with no traceback or file contents.

### User Story 3 - A missing NVD key is reported as missing (Priority: P3)

**Acceptance Scenarios**:

1. **Given** `nvd-cve` is installed with no `NVD_API_KEY`, **When** readiness runs, **Then** the result is `configuration_required` / `missing_credentials` naming `NVD_API_KEY`, and the server is not launched.
2. **Given** the catalog or setup prompt describes the key, **Then** it says the key is required.

### Edge Cases

- `mcp_servers: {}` or an empty block; an inline mapping with entries; duplicate `mcp_servers` keys; tab indentation; list items in the block.
- Quoted server names; comments inside and after the block; a block followed by other top-level keys; no trailing newline; CRLF line endings.
- A block scalar in the last entry that contains `#` lines.
- A config or sidecar path that is a symlink is refused, as today.

## Requirements

- **FR-001**: The translator MUST add only server names missing from the existing block.
- **FR-002**: It MUST NOT modify, reorder or remove any existing line, except an empty `mcp_servers` value that it fills.
- **FR-003**: It MUST write differing definitions to the sidecar and name them in a warning, without printing values.
- **FR-004**: It MUST leave the config unchanged when it does not recognize the block's shape.
- **FR-005**: It MUST stay standard-library only.
- **FR-006**: Readiness MUST accept PyYAML or ruamel.yaml, and the installer MUST select an interpreter that has one.
- **FR-007**: `NVD_API_KEY` MUST be required in the readiness contract, the catalog and the setup text.

## Success Criteria

- **SC-001**: A re-run that adds a component needs no manual YAML merge.
- **SC-002**: Regression tests for each scenario fail on the base commit and pass with the change.

## Out of scope

Updating existing entries, for example turning on a server after its key is added. That would overwrite operator edits. Deleting old sidecar files. The `netclaw setup` engine, which has its own Hermes registration path.
