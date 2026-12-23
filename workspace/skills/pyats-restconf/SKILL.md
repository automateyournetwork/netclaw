---
name: pyats-restconf
description: "RESTCONF and YANG on Cisco IOS XE - find the right model on the device, read selected structured state, and make one small approved change. Use when no Genie parser covers a command, when only a few fields are needed, or when someone asks for RESTCONF, YANG, native, IETF or OpenConfig data. For ordinary show commands use `pyats-network`; for Catalyst Center or NSO use their own skills."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# RESTCONF and YANG

`GET` is a read. **`POST`, `PUT`, `PATCH` and `DELETE` change the device and need explicit approval.** The
tool does not block dangerous requests, so the limits below matter.

Static mode uses the commands below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Check the connection

The device needs `restconf` and an HTTPS server, and a `rest` connection in the testbed. If it also has an
`ssh` connection, set `via: ssh` under `connections.defaults`.

**`CERTIFICATE_VERIFY_FAILED`** means the device's certificate is not trusted. Never turn checking off
yourself: the login would then go to anything that answers at that address. Offer these choices:

1. Give the device a certificate from your CA that includes its address, and set `verify: /path/ca.pem`
   under the `rest` connection. This is the right fix.
2. In an isolated lab only, the engineer can decide to set `verify: false`. Record that decision.

## 2. Find the model

Search the device's own list before guessing a path. It is about 40 KB, so filter it rather than showing it.

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_rest_request '{"device_name":"SW1","method":"GET","api_url":"/restconf/data/ietf-yang-library:modules-state/module?fields=name;revision"}'
```

| Need | Models |
|---|---|
| State and counters | `Cisco-IOS-XE-<feature>-oper`, such as `-interfaces-oper`, `-environment-oper`, `-stack-oper` |
| Full IOS XE configuration | `Cisco-IOS-XE-native` |
| Vendor-neutral configuration and state | `openconfig-*`, `ietf-*` |

## 3. Read only what is needed

- Add `?fields=a;b;c/d` to choose fields.
- Pick one list entry with `=<key>`, and write `/` in a key as `%2F`.
- Never read all of `Cisco-IOS-XE-native:native`. It is the whole configuration, including secrets.

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_rest_request '{"device_name":"SW1","method":"GET","api_url":"/restconf/data/Cisco-IOS-XE-interfaces-oper:interfaces/interface=GigabitEthernet1%2F0%2F37?fields=name;admin-status;oper-status;statistics/in-errors"}'
```

| Result | Meaning |
|---|---|
| 200 with data | Good. Name the model and path in the answer |
| 200 with only empty containers | The feature is probably not configured. Confirm before saying so |
| 204 | Nothing at that path |
| 404 | Wrong path, or nothing there. **Not proof that the feature is healthy or absent** |
| 401 or 403 | Login or privilege problem |

## 4. Change one thing

1. `GET` the exact resource and keep the answer. It is the undo value.
2. Show the method, path, body and undo request. Get approval.
3. `PATCH` the smallest resource, one leaf where possible:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_rest_request '{"device_name":"SW1","method":"PATCH","api_url":"/restconf/data/Cisco-IOS-XE-native:native/interface/GigabitEthernet=1%2F0%2F37","payload":"{\"Cisco-IOS-XE-native:GigabitEthernet\":[{\"name\":\"1/0/37\",\"description\":\"Lab bench 4\"}]}"}'
```

4. `GET` it again. A 204 alone is not proof. Confirm the value, and that service on that port still works.
5. To undo, `PATCH` the old value back. If there was none, `DELETE` that one leaf.

**Never `PUT` or `DELETE` a container, a list or a list entry.** `PUT` replaces everything below the path,
and `DELETE` removes it. RESTCONF has no rollback, and each change takes effect immediately. For changes that
touch several places or could cut off access, use `pyats-netconf` or `pyats-config-mgmt`.

The change is in the running configuration only. Save it only if asked.

Record the request, approval, path, result and undo in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, model and path, values read, any approved change with its read-back and undo request.","artifacts":[]}'
```

## Limits

Live-tested on a Catalyst 9300-48T with IOS XE 26.02.01. Other platforms and releases offer different models.
