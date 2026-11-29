# Protected login

POST /api/hud/owner/session accepts exactly username and password for named access. Legacy installations accept their existing ticket. Protected transport, origin, installation pinning, bootstrap header and cookie rules continue to apply. GET validates current authority and DELETE requires the current CSRF token. The emergency credential and any recovery grant are accepted only by trusted local Border administration. Members cannot serve these routes.

The server may return a reference_subject equal to the authenticated principal's subject for a secondary account. The browser, editor and Mobile scope local operation references using that value. The server reserves the original installation history namespace for the verified original owner. The client never sends reference_subject as authority.

A committed disable, revoke or policy restriction invalidates the next protected authorization and the response delivery check. Normal sessions have an eight-hour hard and thirty-minute idle deadline. Failed sign-in attempts on a known account apply a sixty-second cooldown after five failures. A restored administrator has a five-minute restricted-policy sign-in window. Custodian factors carry 256 bits of installation-generated randomness and authorize one recovery grant.

## Named account management

An administrator can list the accounts at a standalone Border or within its HA group. The directory returns each account's login name, immutable subject, display name, administrator flag and disabled flag. Entries are sorted by login name. Each directory supports up to 256 accounts within a 48 KiB encoded response. Creating or editing an account beyond either bound fails atomically. Password verifiers and recovery credentials stay inside the authority.

| Action | Caller and effect |
| --- | --- |
| Add | An administrator supplies a unique login name, display name, initial password and administrator flag. The account receives a new subject. |
| Update | An administrator changes the display name and administrator flag. An administrator may demote themselves only after proving their current password. A peer cannot demote them. |
| Disable or enable | An administrator changes sign-in eligibility. Re-enabling an account retains its subject and requires a fresh login. |
| Revoke | An administrator invalidates all sessions for the selected account, across all Borders in the HA group. The account may sign in again if enabled. |
| Reset password | An administrator can replace the password of an account that has never been an administrator. The account keeps its existing enabled or disabled state. |
| Change own password | Any active named user can replace their own password by supplying both the current and new passwords. Sending another person's name fails. Five failed current-password proofs impose the account's 60-second cooldown. |

Changes to an existing account invalidate its previous sessions. Other accounts' sessions continue. The login name and subject remain fixed across a display change, promotion, password change and disable/enable cycle. Both authorities prevent disabling or demoting the last enabled administrator, including when two administrators act concurrently. Every committed account mutation records its action, acting subject and target login name in the identity audit.

Administrators retain independent credential ownership after voluntary demotion. Their password can be changed by the account holder using the current password. A pre-enrolled custodian can restore a currently designated administrator through trusted local management. Routine administrator password reset cannot confer the original owner's protected execution identity. Restoring a disabled administrator is an explicit emergency action.

For an upgrade from a pre-directory HA build, the Border reconstructs names from confirmed logins and retained account-creation audit events. The original HA row stored only a one-way hash of the login name. If an original name is still unknown, signing in with that name registers it. An administrator can also name an existing account in a management action. The directory reports `directory_reauthentication_required` until every entry can be identified. The standalone account database already contains each login name.

## Client account API

`GET /api/hud/owner/accounts` returns an authenticated administrator's bounded account directory. `POST /api/hud/owner/accounts` accepts one account change and returns `{"updated":true}` on commit. Mutations require the session cookie, its CSRF token, the installation header and a matching origin. An HA client also supplies the pinned cluster ID and generation. The private bridge checks the session and CSRF again. The authority rechecks role and account state as part of the mutation. A successful self-change revokes the old session. A fresh sign-in uses the replacement password. An ambiguous mutation response requires inspection of the affected account before retry.

The supported actions are `add`, `update`, `disable`, `enable`, `revoke`, `reset-password` and `change-password`. Custodian enrollment, granting emergency access and restoring an administrator use the trusted local CLI. The public capability `identityAdministration: {"schema":1}` selects these account-management controls for compatible clients.
