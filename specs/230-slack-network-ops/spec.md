# Request NetClaw Network Ops from Slack

**Feature branch** `230-slack-network-ops` · **Created** 2026-12-15

The owner can already mention the gateway Border in Slack. A request to run the existing NetClaw Network Ops agent finds old sessions but cannot start a report. The owner wants a link in the originating Slack thread when a person needs to review the report. This is a separate opt-in capability of the gateway from spec 222.

## User scenarios and testing

### US1 — Start one named read-only report (P1)

As the authorized operator, I want to ask NetClaw to run NetClaw Network Ops with a specific investigation and receive a reference to the new run.

- Given my authorized workspace, channel and user, when I explicitly request a run with a report subject, then exactly one new session uses the saved agent and I receive a reference in that thread.
- Given an explicit launch with no subject, ask for a subject unless the operator enabled the fixed inventory summary. That option requests only NetBox device and CML lab counts. Never choose a device or start an empty run.
- Given a different sender, bot, unrelated channel, edited message, forwarded quote, expired event or unrecognized destination, then no new session starts. Ordinary Slack conversations retain the existing routing and tool limits.

### US2 — Find the human review (P1)

As the reviewer, I want to open Work Center when the report is ready.

- When a new run has a visible pending work item, the same thread gets the verified Work Center link. A failed check must never produce a guessed item URL. The user signs in and makes the decision there.
- Report confirmed session outcomes accurately. Completion alone never implies that the person approved the report. No Slack interaction claims, approves, rejects or completes a work item. A report, reviewer comment or topology never goes to a channel automatically.

### US3 — Recover safely (P2)

As an operator, I want a retry or restart to keep the original run without duplicating it.

- Repeated delivery of the same message produces at most one start and one notice per approval. An uncertain start must remain uncertain. It must never be replayed on restart.
- When no agent is configured, its identity or reviewed scope changes, or access fails, the operator gets a clear reason without credentials. Existing member permissions stay unchanged.

### Edge cases

A session can be running without a work item, or contain multiple work items. Replies must stay pinned to the requesting conversation. A duplicate event, missing API response, slow platform, unexpected redirect or application restart must not release a second launch. Historical sessions never stand in for a new one.

## Requirements

- **FR-001** Require explicit opt-in, the configured owner in the intended Slack workspace and channel, and a fresh, original human request. Preserve normal Border chat.
- **FR-002** Only the reviewed NetClaw Network Ops definition can be started. Pass a bounded read-only report request. Use the supplied subject or the explicitly configured counts-only default. Reject mutation requests. No user-selected endpoint or arbitrary agent.
- **FR-003** Record the request before dispatch. Keep private, bounded recovery records with minimal identifiers and no tokens, report content or raw chats. Resume checks without repeating launch attempts.
- **FR-004** Correlate each pending approval and final status to this run and thread. Send a verified, credential-free Work Center link and minimal reference. Only people act in Work Center.
- **FR-005** Report a failed, inaccessible, timed out or uncertain run honestly. Retain attribution without posting private details. Keep other gateways and the general Itential member unchanged.
- **FR-006** Make rollout reversible, document the installation and verify both disabled and enabled behavior.

### Key entities

A request binds an authorized Slack user, channel, workspace and original message to a private run. An approval belongs to that run and an assigned person in Work Center. The configured agent defines the allowed investigation and the approval step.

## Success criteria

- **SC-001** One eligible request produces exactly one session for the intended agent. Replays and denied cases produce zero additional sessions.
- **SC-002** Every observed pending approval yields one link in its original thread during normal service. Zero approval actions are taken by NetClaw.
- **SC-003** A restart while waiting continues the original run. A missing response never causes a second launch. Failed reports are never advertised as approved.
- **SC-004** Normal chat and read-only member behavior pass regression tests. No installation secrets, network reports or real workspace identifiers appear in source, test fixtures or bot notifications.
- **SC-005** An operator can enable and disable the feature on one gateway, verify it, and recover its earlier operation independently of the other gateway.

## Assumptions and clarifications

The owner requested the existing read-only NetClaw Network Ops agent and human approval links. The saved agent requires a request and presents its report for human review. There is no permission to change device configuration, alter approval decisions, grant general platform execution rights, or publish an additional source release. The owner authorized one real read-only session with status and a Work Center link in the original thread. Further testing uses synthetic events and responses.
