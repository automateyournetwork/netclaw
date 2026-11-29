# R15a design decisions

## Risk members

The existing protected service created its operator bridge on a Border. Source inspection also found the legacy owner CLI, the ordinary member HUD and OpenClaw gateway startup. A real Hermes worker exposed a further operator path through its execution broker. The setup and runtime now select the outbound federation service for members and check persisted role evidence at human entry points. The receiver-only Hermes broker grants machine work scoped to the enrolled request. Its descriptor carries no operator key.

## Standalone identity

The existing owner subject and retained operation references predate named accounts. A one-use claim verifies ownership before converting the original identity. Distinct stable subjects and per-account session revocation preserve attribution. Ordinary sign-in and cookie validation use the existing protected session endpoint. The owner selected local named accounts and independently held emergency access on a reachable Border.

## Group identity

The owner selected a single identity namespace per HA group, with quorum required. The signed manifest's optional `identity_policy` binds the choice to its group and generation. The group stores bounded account summaries, salted verifiers, session hashes and epochs, custodian factor hashes, single-use grant records and audit entries. Each identity mutation compares the required account, policy, session, audit, leader and control revisions in a quorum transaction. A returned account, cookie, grant or audit acknowledgment follows a confirmed commit. A node-local account database cannot substitute for a missing quorum.

Sessions use the issuing installation and exact HTTPS origin. Each selected node verifies the group, generation, key and current authority. A replacement generation recovered from an old snapshot fences identity data and first-admin bootstrap. Existing lab manifests retain their original signed access mode. A named group cannot restore into a lab group.

## User administration

The owner requires the full user lifecycle in ordinary VS Code, Mobile and HUD workflows. The same authenticated, CSRF-protected Border contract supports each interface. An identity administrator can manage the directory and the account holder can change their own password. Emergency redemption requires the independently trusted management channel. Channel and group workers have no access to this route. Multi-user resource authorization and delegated protected execution remain R17.

## Qualification decisions

Use isolated Mac workers with both harnesses, disposable GCP resources within the owner's shared USD 2 ceiling, and a new local three-voter HA group. The signed HA topology used separate hostnames per node so browser cookies keep their genuine host boundary. The test DNS mapping resolved only those reserved campaign hostnames to loopback. No previously retired cloud or HA campaign is required.
