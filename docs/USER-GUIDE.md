# NetClaw 2.0 User guide

This guide is for people who use a multi-user NetClaw that their organisation runs: how to sign in, keep your own conversations and memory, share findings with your team, and approve changes. Administrators should read the [Admin guide](ADMIN-GUIDE.md).

## What is yours and what is shared

| | Who can see it | Labelled |
|---|---|---|
| Your conversations, files, Canvas and terminals | Only you | **Personal** |
| Your memory (things NetClaw remembers about your work) | Only you | **Personal** |
| Team knowledge (reviewed findings your team published) | Everyone with read access to its scope | **Shared** |
| Operations and approvals | You, the reviewer, and auditors | Shown with who requested and who approved |

Administrators cannot read your private workspace. Signing in to the Border does not make you an administrator. You can do only what an administrator has granted you, and the clients hide anything you are not allowed to do.

At the top of every screen you can see who you are signed in as, your role, and how you signed in. For example: *Signed in as Alice · Operator · Resource roles: Engineer · via Company sign-in*.

## Signing in

You need the Border's HTTPS address from your administrator. On your first connection, check the installation it shows against the one your administrator gave you.

| Client | Local account | Company sign-in (SSO) |
|---|---|---|
| **HUD** (browser) | Open the Border address and choose **Named account**. Enter your username and password | Choose your provider's button and complete its sign-in |
| **VS Code** | Command Palette → **NetClaw: Sign in to Cloud Border** → **Named account** | **Sign in to Cloud Border** → your provider. VS Code shows a code; enter it in the browser page that opens |
| **Mobile** | On the cloud Border screen, verify the origin and installation, then sign in | Pick your provider. The system browser opens and returns to the app |
| **Command line** | n/a | `netclaw sso login --origin <https-origin> --installation <uuid> --provider <id>`. Also `status`, `renew` and `logout` |

**Signing out:**
- **HUD:** use **Sign out**. Tick *Also sign out of the identity provider* to end your provider session too.
- **VS Code:** use **Sign out of Cloud Border**.
- **Mobile:** use **Sign out**.

If the Border cannot be reached, your device still forgets the session, and the sign-out is sent the next time the Border is reachable.

Your session can end for other reasons. Your administrator may disable you, your provider may remove you, or your company sign-in may log you out. When that happens, sign in again. If you are no longer permitted, you will be told.

## Conversations, Canvas and terminals

**HUD:** open **Private workspace**.
- **Conversations:** start one and ask NetClaw questions. Attachments you add stay in that conversation.
- **Canvas:** private drafts and documents. Edits check that you are editing the latest version, so two tabs never overwrite each other.
- **Terminal:** commands run through your organisation's approved worker, under your identity.

**VS Code:** use **NetClaw: Open Private Workspace**, **Open Chat** or **Open Canvas**.

Conversations are kept for your organisation's retention period, 90 days by default. After that they are removed as a whole.

## Personal memory

NetClaw remembers useful facts from your conversations. It never captures question-only turns or private instructions. Only you can see your memory.

| You want to | HUD | VS Code |
|---|---|---|
| See what NetClaw remembers | **Personal memory** | **Open Private Workspace** → **Personal memory** |
| Fix something wrong | **Correct memory** → **Save correction** | Same, from the memory list |
| Remove something | **Erase memory**. It cannot be brought back by an old edit or a retry | Same |
| Take a copy | Export (documented records only) | Same |

## Team knowledge

Team knowledge holds reviewed findings your team can reuse. For example, *"this OSPF flap on site 2 was the MTU mismatch, fixed by ..."*.

1. **Publish:**
   - From a conversation, choose **Preview for team**.
   - Check exactly what will be shared, including the affected devices, technologies, confidence and evidence.
   - Then submit it.
2. **Review:** a different person with the reviewer permission approves or rejects it. You cannot approve your own entry.
3. **Search:** use **Search authorized knowledge**. You only ever see entries whose scope you can read.
4. **Before reusing a past fix:** NetClaw checks the current state of the network first, and tells you when an entry may be stale.

Each entry shows its author, when it was verified, and what it supersedes.

## Approvals

A high-impact change needs a **different person** to approve it.

**As the requester:**
1. Prepare the change from a published template (**Prepare change review**).
2. Wait for approval.
3. Run it with **Approved change for execution**.

If you lose the reply, use **Check original status** with the review ID. Never start the change again.

**As the reviewer:**
1. Open your review inbox (**Resource Access** in VS Code, or **Review assignments** in the HUD).
2. Check the before and after values, the devices, the revision, the digest and the change record.
3. Approve or reject.

On Mobile you confirm with Face ID, Touch ID or your passcode.

## Mobile notes

The app holds your session on this device only.
- **Remove this device** signs the phone out and deletes the phone's identity key.
- A phone bound to an account that uses company sign-in must see that sign-in again within 8 hours.
- For platform limits, see [Mobile platform limits](MOBILE-PLATFORM-LIMITS.md).

## Using NetClaw alone (no Border)

If you run NetClaw on your own machine without a Border, everything is yours and nothing in this guide about sharing or approvals applies. This includes using NetClaw skills and MCP servers directly from Claude Code or Codex. See [Raw harness](RAW-HARNESS.md).
