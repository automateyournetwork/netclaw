import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createMcpConfiguration } from "../mcp-configuration.js";
import { ENV_MAP } from "../env-map.js";
import { parseEnvData } from "../src/security/private-files.js";
test("dynamic pyATS policy removes static-path requirement without claiming readiness", () => {
  for (const mode of ["static", "dynamic"]) {
    const snapshot = createMcpConfiguration({getFile: () => "/missing/fixture.env",
      getValues: () => ({NETCLAW_TESTBED_MODE: mode, NETCLAW_TESTBED_SOURCES: mode === "dynamic" ? "netbox" : ""}),
      mapping: ENV_MAP, installationId: "x"}).snapshot();
    const pyats = snapshot.integrations.find(d => d.id === "pyats");
    assert.equal(pyats.fields.find(f => f.key === "PYATS_TESTBED_PATH").requirement,
      mode === "dynamic" ? "optional" : "required");
    assert.equal(pyats.fields.find(f => f.key === "PYATS_TESTBED_PATH").isSet, false);
  }
});
test("every known MCP has a scoped descriptor; aliases and unknown secrets are honest", () => {
  const s = createMcpConfiguration({
    getFile: () => "/missing/fixture.env",
    getValues: () => ({ CVPTOKEN: "sentinel-secret" }),
    mapping: ENV_MAP,
    installationId: "x",
  }).snapshot();
  assert.equal(s.integrations.length, Object.keys(ENV_MAP).length);
  assert.ok(!JSON.stringify(s).includes("sentinel-secret"));
  assert.equal(
    s.integrations
      .find((d) => d.id === "arista")
      .fields.find((f) => f.key === "CVPTOKEN").kind,
    "secret",
  );
  assert.deepEqual(s.integrations.find((d) => d.id === "catc").components, [
    "catc",
  ]);
  assert.ok(
    !s.integrations
      .find((d) => d.id === "catc")
      .fields.some((f) => f.key === "CCC_PWD"),
  );
  assert.ok(
    s.integrations
      .find((d) => d.id === "pyats")
      .fields.find((f) => f.key === "NETCLAW_PASSWORD")
      .sharedWith.includes("asa"),
  );
});
test("Panorama and SolarWinds expose separate settings without disclosing credentials", () => {
  const snapshot = createMcpConfiguration({
    getFile: () => "/missing/fixture.env",
    getValues: () => ({ PANORAMA_API_KEY: "fixture-key", SOLARWINDS_PASSWORD: "fixture-password" }),
    mapping: ENV_MAP,
    installationId: "x",
  }).snapshot();
  const panorama = snapshot.integrations.find(d => d.id === "paloalto");
  const orion = snapshot.integrations.find(d => d.id === "solarwinds");
  assert.deepEqual(panorama?.components, ["panorama"]);
  assert.deepEqual(orion?.components, ["solarwinds"]);
  assert.deepEqual(orion.fields.filter(f => f.requirement === "required").map(f => f.key),
    ["SOLARWINDS_HOST", "SOLARWINDS_USERNAME", "SOLARWINDS_PASSWORD"]);
  for (const [card, key] of [[panorama, "PANORAMA_API_KEY"], [orion, "SOLARWINDS_PASSWORD"]]) {
    const credential = card.fields.find(f => f.key === key);
    assert.equal(credential.kind, "secret");
    assert.equal(credential.isSet, true);
  }
  assert.equal(orion.fields.find(f => f.key === "SOLARWINDS_VERIFY_TLS").kind, "boolean");
  assert.doesNotMatch(JSON.stringify(snapshot), /fixture-key|fixture-password/);
});
test("Tines exposes its settings with the API key as a secret and write/run switches as booleans", () => {
  const snapshot = createMcpConfiguration({
    getFile: () => "/missing/fixture.env",
    getValues: () => ({ TINES_API_TOKEN: "fixture-tines-key" }),
    mapping: ENV_MAP,
    installationId: "x",
  }).snapshot();
  const tines = snapshot.integrations.find(d => d.id === "tines");
  assert.deepEqual(tines?.components, ["tines"]);
  assert.deepEqual(tines.fields.filter(f => f.requirement === "required").map(f => f.key),
    ["TINES_TENANT", "TINES_API_TOKEN"]);
  const key = tines.fields.find(f => f.key === "TINES_API_TOKEN");
  assert.equal(key.kind, "secret");
  assert.equal(key.isSet, true);
  for (const flag of ["TINES_ALLOW_WRITES", "TINES_ALLOW_RUN"]) {
    assert.equal(tines.fields.find(f => f.key === flag).kind, "boolean");
  }
  assert.doesNotMatch(JSON.stringify(snapshot), /fixture-tines-key/);
});
test("Proxmox exposes its settings with the token secrets hidden", () => {
  const snapshot = createMcpConfiguration({
    getFile: () => "/missing/fixture.env",
    getValues: () => ({ PROXMOX_TOKEN_SECRET: "fixture-pve-secret", PROXMOX_MCP_TOKEN: "fixture-bearer" }),
    mapping: ENV_MAP,
    installationId: "x",
  }).snapshot();
  const proxmox = snapshot.integrations.find(d => d.id === "proxmox");
  assert.deepEqual(proxmox?.components, ["proxmox"]);
  for (const key of ["PROXMOX_TOKEN_SECRET", "PROXMOX_MCP_TOKEN"]) {
    const field = proxmox.fields.find(f => f.key === key);
    assert.equal(field.kind, "secret");
    assert.equal(field.isSet, true);
  }
  assert.doesNotMatch(JSON.stringify(snapshot), /fixture-pve-secret|fixture-bearer/);
});
test("UniFi exposes its settings with the key and bearer hidden", () => {
  const snapshot = createMcpConfiguration({
    getFile: () => "/missing/fixture.env",
    getValues: () => ({ UNIFI_API_KEY: "fixture-unifi-key", UNIFI_MCP_TOKEN: "fixture-bearer" }),
    mapping: ENV_MAP,
    installationId: "x",
  }).snapshot();
  const unifi = snapshot.integrations.find(d => d.id === "unifi");
  assert.deepEqual(unifi?.components, ["unifi"]);
  for (const key of ["UNIFI_API_KEY", "UNIFI_MCP_TOKEN"]) {
    const field = unifi.fields.find(f => f.key === key);
    assert.equal(field.kind, "secret");
    assert.equal(field.isSet, true);
  }
  assert.doesNotMatch(JSON.stringify(snapshot), /fixture-unifi-key|fixture-bearer/);
});
test("scoped save preserves unrelated values, verifies replacement, rejects stale and cross-card changes", (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "nc151-env-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const file = path.join(dir, ".env");
  fs.writeFileSync(file, "NETBOX_TOKEN=old-sentinel\nOTHER=keep\n");
  const svc = createMcpConfiguration({
    getFile: () => file,
    getValues: () => parseEnvData(fs.readFileSync(file, "utf8")),
    mapping: ENV_MAP,
    installationId: "x",
  });
  const s = svc.snapshot();
  const req = {
    integrationId: "netbox",
    revision: s.revision,
    confirm: true,
    changes: {
      NETBOX_TOKEN: { intent: "replace", value: "new-sentinel" },
      NETBOX_URL: { intent: "replace", value: "https://netbox.example" },
    },
  };
  const out = svc.save(req);
  assert.equal(out.saved, true);
  assert.equal(out.runtimeLoaded, "unverified");
  assert.ok(!JSON.stringify(out).includes("new-sentinel"));
  assert.equal(parseEnvData(fs.readFileSync(file, "utf8")).OTHER, "keep");
  assert.equal(fs.statSync(file).mode & 0o777, 0o600);
  assert.throws(() => svc.save(req), /changed/);
  assert.throws(
    () =>
      svc.save({
        ...req,
        revision: out.revision,
        changes: { OTHER: { intent: "clear" } },
      }),
    /belong/,
  );
  const done = svc.save({
    ...req,
    revision: out.revision,
    changes: { NETBOX_TOKEN: { intent: "clear" } },
  });
  assert.equal(done.fields.find((f) => f.key === "NETBOX_TOKEN").isSet, false);
});

test("Communication analysis exposes its sources with the BIG-IP password as a secret (spec 262)", () => {
  const snapshot = createMcpConfiguration({
    getFile: () => "/missing/fixture.env",
    getValues: () => ({ REACHABILITY_F5_PASSWORD: "fixture-reachability-password" }),
    mapping: ENV_MAP,
    installationId: "x",
  }).snapshot();
  const reach = snapshot.integrations.find(d => d.id === "reachability");
  assert.deepEqual(reach?.components, ["reachability"]);
  const secret = reach.fields.find(f => f.key === "REACHABILITY_F5_PASSWORD");
  assert.equal(secret.kind, "secret");
  assert.equal(secret.isSet, true);
  assert.equal(reach.fields.find(f => f.key === "REACHABILITY_INSECURE").kind, "boolean");
  assert.equal(reach.fields.find(f => f.key === "REACHABILITY_LAB_ALLOW_UNKNOWN_SSH").kind, "boolean");
  assert.ok(reach.fields.some(f => f.key === "REACHABILITY_SOURCE_PROFILES"));
  assert.ok(reach.fields.some(f => f.key === "REACHABILITY_EVIDENCE_PROFILE"));
  assert.ok(reach.fields.some(f => f.key === "REACHABILITY_KNOWN_HOSTS"));
  assert.doesNotMatch(JSON.stringify(snapshot), /fixture-reachability-password/);
});

test("configuration baseline has one private snapshot setting and no device credential fields", () => {
  const value = createMcpConfiguration({
    getFile: () => "/missing/fixture.env", getValues: () => ({}), mapping: ENV_MAP, installationId: "x",
  }).snapshot().integrations.find(row => row.id === "baseline");
  assert.deepEqual(value.components, ["baseline"]);
  assert.deepEqual(value.fields.map(field=>field.key), ["NETCLAW_BASELINE_SNAPSHOT"]);
  assert.equal(value.fields[0].kind, "path");
});
