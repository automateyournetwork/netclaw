# Schedule a saved workflow from the HUD

Use **Workflow Studio** to run a saved report once or every day. OpenClaw cron starts each occurrence. Choose native NetClaw or optional Swamp for the whole workflow. You can close the browser after registration. Keep the gateway, GAIT session and approved providers available at run time.

**A schedule can start real device reads without another prompt.** The report stays private. The job sends no messages or alerts. Each run bypasses model inference, so its token counters and chat accuracy are inapplicable.

## Enable scheduling

1. Use a [private Linux OpenClaw installation](WORKFLOW-EDITOR.md#enable-the-editor) and its default local main workspace. Save a repeatable operations workflow. For a first test, try the [local subnet example](WORKFLOW-EDITOR.md#start-with-a-local-report) without routers.
2. Follow the [Studio plugin setup](../extensions/openclaw/studio-receipt/README.md#install-for-a-single-linux-operator). Scheduling requires OpenClaw cron with command payload support, a local token-authenticated gateway, the explicitly enabled and allowed plugin, both `enableRun` and `enableSchedule`, and the trusted `openclawBinDir`. For Swamp, complete the [optional setup](WORKFLOW-COMPOSER.md#optional-swamp-setup) as the gateway account and configure `swampBinDir` for a private installation.
3. Start the loopback HUD with **both** switches in its server environment. From a prepared checkout on the Linux host, run the following.

   ```sh
   cd ui/netclaw-visual
   NETCLAW_STUDIO_EDITOR=1 NETCLAW_STUDIO_SCHEDULES=1 npm run dev
   ```

4. Sign in as the local owner with `netclaw hud open`. Open **Workflow Studio → Manage schedules** to inspect existing entries. An empty list alone cannot verify gateway access or cron support.

Restarting the HUD without the scheduling switch hides browser management. **Existing jobs remain registered.** Remove unwanted schedules before disabling their management path.

## Create a schedule

1. In **Open visual editor**, select a saved operations version and choose **Load version**, or save a new graph. A version containing a one-use snapshot cannot be scheduled, even once.
2. Select **Schedule workflow**. Set **Schedule engine** to **Native** or **Swamp**. This field starts with the saved default, independently of the engine chosen for a manual run. The schedule uses that choice for every occurrence. The saved version stays unchanged.
3. Choose **Frequency** and enter a time.

   | Frequency | Input | How it runs |
   |---|---|---|
   | Daily | **Daily time** `07:00` and **Time zone (IANA)** `America/Toronto` | Targets 07:00 local time each day. The corresponding UTC time changes with daylight saving time. |
   | Once (UTC) | A future **Run once (UTC)** date and time | Enter UTC directly. The browser applies no local time conversion. Choose a time several minutes ahead. At least 60 seconds must remain at registration. |

4. Choose **Review schedule**. Check the name, version, definition digest, engine, target aliases, dependencies and time zone. **Approve schedule** authorizes future runs. It never requests an immediate manual run. A new review in the same browser session replaces the previous one. Approvals expire after five minutes.
5. Check the **Studio schedule ID**, state and next UTC occurrence. An identical retained registration returns the existing schedule. Saving a new version does not move an existing timer. To change a schedule, review and remove the old one, then create its replacement.

Daily schedules can skip a nonexistent local minute during a clock change. If the hour repeats, Studio allows at most one start per schedule per local date. Space out long jobs. A waiting job must start less than ten minutes after its due time. The execution timeout is 40 minutes.

## Inspect a result

Open **Manage schedules** and choose **Refresh schedules** for a current list. Select the exact entry and choose **Refresh selected** to check its state. These checks never request a run. The list includes retained Studio schedules from chat, including older sources that the editor cannot create.

| State | What to check |
|---|---|
| Active | Verify the intended version, engine, time and next UTC occurrence. |
| Queued or running | The worker may still be waiting for an earlier job. A displayed run can belong to a previous slot. Verify its UTC slot before using it. |
| Completed | A one-time schedule finished. It remains listed until removed. |
| Pending, removing, disabled or unlinked | Registration, removal or the link to OpenClaw needs investigation. Check the gateway and existing records before creating another schedule. |
| Unconfirmed | The latest outcome is uncertain. A visible slot or run can belong to an earlier occurrence. Check its UTC time, run history and GAIT before attempting any replacement. |

Use **Open verified report** for a linked result in the latest ten runs of that version. If it is older, use **Find this run in private webchat** for the exact report command or page through [verified history](WORKFLOW-HUD.md#recover-a-result-after-a-lost-reply).

In **Evidence**, match the Studio schedule ID and UTC slot. Each completed occurrence has a distinct NetClaw run ID and GAIT evaluation. A Swamp execution also has an engine history ID. A scheduled report can mention “Direct Studio command” because cron uses the direct command internally. The **Scheduled** label and slot identify the trigger. A cron status alone cannot establish that device reads succeeded. Check the report for skipped steps and missing measurements.

## Compare two scheduled runs

If one execution per engine is authorized, schedule the same version twice with enough time between them. Choose a separate version for a benchmark so other runs do not interrupt the pair.

1. Choose **Back to library**, select the saved version and set **Runs per page** to `2` when those are the latest two runs.
2. Open each report. Check that both triggers are **Scheduled** and match each engine's run to its own schedule ID and slot.
3. In **Compare engines**, select **1 pair** and expand **Inspect pair identities and outcomes**. Match both run IDs to the reports. Check status, result digest and coverage before comparing workflow time.

The comparison uses adjacent runs. An intervening run can change which pair appears. Workflow time excludes the wait for cron to start. One pair cannot establish typical speed or token savings. See [how Studio compares engines](WORKFLOW-HUD.md#compare-the-engines) for larger windows.

## Recover or remove

If a registration reply is lost before you receive an ID, choose **Refresh schedules**. Match the name, version, engine, source, local time and zone or one-time UTC timestamp. Select that entry to recover its full **Studio schedule ID**. Check the state and next UTC start. If several records could match, reconcile them before creating or removing anything.

Recovery leaves the list unselected so you can pick the exact entry. New schedule changes stay blocked until you return to the library and choose **Dismiss after checking history**. Do this only after verifying the original outcome. Reopen **Manage schedules** and select the same ID before any follow-up change.

If a removal reply is lost, look for the original ID first. The [private chat commands](../extensions/openclaw/studio-receipt/README.md#schedule-a-saved-workflow) inspect the same records. For example, send `/studio-schedule list`, then use the Studio UUID with `/studio-schedule show SCHEDULE_UUID`.

An interrupted removal can leave a **removing** entry after OpenClaw deleted the job. The HUD refuses to remove a linked entry when its gateway job cannot be matched. Check the full cron inventory, including disabled jobs, on the trusted gateway. Only after confirming the original job was deleted, use `/studio-schedule remove SCHEDULE_UUID` in private administrator webchat to clear that remaining Studio entry. If the job changed or its identity is uncertain, leave it alone and reconcile the records first.

To stop future starts, select the entry, choose **Review removal**, check the schedule ID and choose **Approve removal**. If the entry changed, refresh it and review again. A run that already claimed a slot may finish. Removal preserves [verified reports and GAIT evidence](WORKFLOW-HUD.md#recover-a-result-after-a-lost-reply). The limit of 20 retained schedules includes completed one-time entries.

After a restart, verify the last UTC slot and next time. OpenClaw decides whether to dispatch a missed occurrence. Studio never starts a slot ten minutes late or later. If Studio reports a changed or unlinked job, inspect its registration before requesting another one. Leave unrelated gateway jobs alone.
