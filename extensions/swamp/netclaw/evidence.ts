// Staged by swamp_evidence.py. This behavior has no broker or network client.
import { z } from "npm:zod@4";

// deno-fmt-ignore
const embedded = "NETCLAW_EVIDENCE_SNAPSHOT";
const count = z.number().int().nonnegative();
const ms = z.number().nonnegative();
const digest = z.string().regex(/^[a-f0-9]{64}$/);
const index = z.number().int().min(1).max(100);
const counters = z.object({
  calls: count,
  cached: count,
  uncached: count,
  output: count,
  reasoning: count,
  total: count,
  turnMs: ms.nullable(),
}).strict();
const summary = z.object({
  index,
  version: count,
  engine: z.enum(["native", "swamp"]),
  scenario: z.enum([
    "healthy",
    "down",
    "busy",
    "missing",
    "gap",
    "cml",
    "mcp",
    "ops",
  ]),
  status: z.enum(["HEALTHY", "WARNING", "INCOMPLETE", "CRITICAL"]),
  workflowMs: ms,
  hasBaseline: z.boolean(),
  guard: z.enum(["absent", "succeeded", "skipped"]),
  alerts: count,
  gaps: count,
  usage: counters.nullable(),
}).strict();
const step = z.object({
  role: z.enum([
    "nodes",
    "peers",
    "management",
    "cpu",
    "memory",
    "cdp",
    "version",
    "subnet",
    "dataset",
    "limits",
    "status",
    "capacity",
    "links",
    "snapshot",
    "comparison",
    "fleetbgp",
    "images",
    "resources",
    "assess",
    "report",
    "advice",
  ]),
  state: z.enum(["succeeded", "skipped"]),
  ms: ms.nullable(),
}).strict();
const observation = z.object({
  metric: z.enum([
    "nodes.booted",
    "peers.established",
    "peers.down",
    "peers.missing",
    "peers.zero",
    "peers.unknown",
    "management.verified",
    "management.failed",
    "management.unknown",
    "cpu.maximum",
    "memory.maximum",
    "cdp.entries",
    "cdp.devices_without_neighbors",
    "version.distinct_versions",
    "dataset.rows",
    "dataset.columns",
    "limits.inline",
    "limits.page",
    "limits.scan",
    "status.routers",
    "status.booted",
    "links.fabric",
    "links.management",
    "links.total",
    "snapshot.devices",
    "comparison.devices",
    "comparison.changed",
    "comparison.unknown",
    "comparison.errors",
    "comparison.changes",
    "fleetbgp.devices",
    "fleetbgp.established",
    "fleetbgp.down",
    "fleetbgp.zero",
    "fleetbgp.unknown",
    "fleetbgp.empty",
    "images.devices",
    "images.distinct_versions",
    "images.bundle",
    "images.packages",
    "images.virtual",
    "images.other",
    "resources.devices",
    "resources.cpu_max",
    "resources.memory_max",
  ]),
  value: count.nullable(),
}).strict();
const detail = summary.extend({
  definition: digest,
  resultDigest: digest,
  observedDigest: digest.nullable(),
  providers: z.object({
    nodeReads: count,
    inventories: count,
    showReads: count,
    healthReads: count.optional(),
    statisticsReads: count.optional(),
    labReads: count.optional(),
    linkReads: count.optional(),
    snapshots: count.optional(),
    comparisons: count.optional(),
    fleetReads: count.optional(),
    ipv4Calculations: count.optional(),
    ipv6Calculations: count.optional(),
    analysisStatus: count.optional(),
    analysisDatasets: count.optional(),
    resultStatus: count.optional(),
  }).strict(),
  metrics: z.array(observation).max(observation.shape.metric.options.length),
  steps: z.array(step).min(1).max(16),
});
const history = z.object({
  total: count,
  page: count,
  pages: count,
  rows: z.array(summary).max(10),
}).strict();
const comparison = z.object({
  native: summary,
  swamp: summary,
  sameVersion: z.boolean(),
  sameScenario: z.boolean(),
  sameResult: z.boolean(),
  sameGuard: z.boolean(),
  swampMinusNative: z.object({
    workflowMs: z.number(),
    usage: z.object({
      cached: z.number(),
      uncached: z.number(),
      output: z.number(),
      total: z.number(),
      calls: z.number(),
      turnMs: z.number().nullable(),
    }).strict().nullable(),
  }).strict().nullable(),
}).strict();

const selection = z.array(z.array(index).length(2)).min(1).max(50);
const batchArgs = z.object({ pairs: selection }).strict();
const totals = z.object({
  calls: count,
  cached: count,
  uncached: count,
  output: count,
  total: count,
  workflowMs: ms,
}).strict();
const benchmark = z.object({
  pairs: selection,
  pairCount: count,
  scenario: summary.shape.scenario,
  version: count,
  nativeFirst: count,
  swampFirst: count,
  native: totals,
  swamp: totals,
  swampMinusNative: z.object({
    calls: z.number().int(),
    cached: z.number().int(),
    uncached: z.number().int(),
    output: z.number().int(),
    total: z.number().int(),
    workflowMs: z.number(),
  }).strict(),
}).strict();

function runs() {
  if (!embedded.startsWith("[")) {
    throw new Error("Stage the evidence behavior using swamp_evidence.py");
  }
  return z.array(detail).min(1).max(100).parse(JSON.parse(embedded));
}

type Row = z.infer<typeof detail>;
function lookup(rows: Row[], index: number) {
  const row = rows[index - 1];
  if (row?.index !== index) throw new Error("Unknown snapshot index");
  if (row.scenario === "ops") checkOperations(row);
  return row;
}

// The saved definition commits to the baseline digest for a comparison.
// A BGP show call is independent of a snapshot or state comparison.
function checkOperations(row: Row) {
  const p = row.providers;
  const roles = row.steps.map((s) => s.role);
  const show = ["peers", "management", "cpu", "memory", "cdp", "version"];
  const fleet = ["fleetbgp", "images", "resources"];
  const guarded = [...show, ...fleet, "nodes", "snapshot", "comparison"];
  const devices = row.steps.filter((s) => guarded.includes(s.role));
  const state = devices[0]?.state ?? "absent";
  const ok = row.steps.filter((s) => s.state === "succeeded");
  const calls = (...names: string[]) =>
    ok.filter((s) => names.includes(s.role)).length;
  const routers =
    row.metrics.find((m) => m.metric === "status.routers")?.value ?? 0;
  // Each fleet command lists the scoped devices once and dispatches once.
  const batches = calls(...fleet) + calls("resources");
  const fleetMetrics = (role: string) => {
    const prefix = role + ".";
    const entries = row.metrics.filter((m) => m.metric.startsWith(prefix));
    if (!calls(role)) return entries.length === 0;
    const fields = observation.shape.metric.options.filter((key) =>
      key.startsWith(prefix)
    );
    const values = new Map<string, number>();
    for (const { metric, value } of entries) {
      if (value === null || values.has(metric)) return false;
      values.set(metric, value);
    }
    const get = (name: string) => values.get(prefix + name) ?? NaN;
    if (
      calls(role) !== 1 || values.size !== fields.length ||
      get("devices") !== routers
    ) return false;
    if (role === "fleetbgp") {
      const active = routers - get("empty") - get("unknown");
      const peers = get("established") + get("down");
      return get("zero") <= get("established") && active >= 0 &&
        active <= peers && peers <= active * 4096;
    }
    if (role === "images") {
      return get("distinct_versions") >= 1 &&
        get("distinct_versions") <= routers &&
        get("bundle") + get("packages") + get("virtual") + get("other") ===
          routers;
    }
    return get("cpu_max") <= 100 && get("memory_max") <= 100;
  };
  const localMetrics = (role: string, fields: string[]) => {
    const entries = row.metrics.filter((m) => m.metric.startsWith(role + "."));
    return calls(role) === 0
      ? entries.length === 0
      : calls(role) === 1 && entries.length === fields.length &&
        fields.every((field) =>
          entries.some((m) =>
            m.metric === role + "." + field && (m.value ?? 0) > 0
          )
        );
  };
  // Non-fleet operations can also contribute alerts and gaps.
  const metric = (key: string) =>
    row.metrics.find((m) => m.metric === key)?.value ?? 0;
  const fleetAlerts = [
    metric("fleetbgp.down") || metric("fleetbgp.zero"),
    metric("images.distinct_versions") > 1,
    metric("resources.cpu_max") > 75 || metric("resources.memory_max") > 75,
  ].filter(Boolean).length;
  const fleetGaps = [
    metric("fleetbgp.empty") || metric("fleetbgp.unknown"),
    metric("images.other"),
  ].filter(Boolean).length;
  const verdict = row.gaps ? "INCOMPLETE" : row.alerts ? "WARNING" : "HEALTHY";
  if (
    row.steps.length < 2 || calls("report") !== 1 ||
    row.status !== verdict || row.alerts < fleetAlerts ||
    row.gaps < fleetGaps + row.steps.length - ok.length ||
    calls("advice", "assess") ||
    row.guard !== state || devices.some((s) => s.state !== state) ||
    row.steps.some((s) => s.state === "skipped" && !guarded.includes(s.role)) ||
    (state === "skipped" && !row.gaps) ||
    (devices.length > 0 &&
      (calls("status") !== 1 || routers < 1 || routers > 6)) ||
    row.hasBaseline !== roles.includes("comparison") ||
    Boolean(row.observedDigest) !== Boolean(calls("peers")) ||
    p.nodeReads !== calls("status", "links", "nodes") ||
    p.healthReads !== calls("capacity") ||
    p.statisticsReads !== calls("capacity") ||
    p.labReads !== calls("status") || p.linkReads !== calls("links") ||
    p.inventories !== calls(...show, "snapshot", "comparison") + batches ||
    (p.fleetReads ?? 0) !== batches || !fleet.every(fleetMetrics) ||
    p.showReads !== routers * calls(...show) ||
    p.snapshots !== routers * calls("snapshot") ||
    p.comparisons !== routers * calls("comparison") ||
    p.analysisStatus !== calls("dataset") ||
    p.analysisDatasets !== calls("dataset") ||
    p.resultStatus !== calls("limits") ||
    !localMetrics("dataset", ["rows", "columns"]) ||
    !localMetrics("limits", ["inline", "page", "scan"]) ||
    p.ipv4Calculations === undefined || p.ipv6Calculations === undefined ||
    p.ipv4Calculations + p.ipv6Calculations !== calls("subnet")
  ) {
    throw new Error("Inconsistent operation evidence at index " + row.index);
  }
}

function brief(row: Row) {
  return summary.strip().parse(row);
}

function compare(a: Row, b: Row) {
  if (a.engine === b.engine) throw new Error("Select one run per engine");
  const [n, s] = a.engine === "native" ? [a, b] : [b, a];
  const sameVersion = n.version === s.version && n.definition === s.definition;
  const sameScenario = n.scenario === s.scenario;
  const sameResult = n.resultDigest === s.resultDigest;
  const sameGuard = n.guard === s.guard;
  const complete = !n.gaps && !s.gaps && n.status !== "INCOMPLETE" &&
    s.status !== "INCOMPLETE";
  const sameInputs = n.scenario !== "ops" ||
    (n.observedDigest === s.observedDigest &&
      JSON.stringify(n.providers) === JSON.stringify(s.providers));
  const match = sameVersion && sameScenario && sameResult && sameGuard &&
    complete && sameInputs;
  const left = n.usage;
  const right = s.usage;
  const usage = left && right
    ? {
      calls: right.calls - left.calls,
      cached: right.cached - left.cached,
      uncached: right.uncached - left.uncached,
      output: right.output - left.output,
      total: right.total - left.total,
      turnMs: left.turnMs === null || right.turnMs === null
        ? null
        : right.turnMs - left.turnMs,
    }
    : null;
  return comparison.parse({
    native: brief(n),
    swamp: brief(s),
    sameVersion,
    sameScenario,
    sameResult,
    sameGuard,
    swampMinusNative: match
      ? { workflowMs: Number((s.workflowMs - n.workflowMs).toFixed(3)), usage }
      : null,
  });
}

function addRun(acc: z.infer<typeof totals>, row: Row) {
  const usage = row.usage;
  if (
    !usage || !usage.calls || usage.reasoning > usage.output ||
    usage.cached + usage.uncached + usage.output !== usage.total
  ) {
    throw new Error("Missing or inconsistent usage at index " + row.index);
  }
  acc.calls += usage.calls;
  acc.cached += usage.cached;
  acc.uncached += usage.uncached;
  acc.output += usage.output;
  acc.total += usage.total;
  // Workflow durations in the run ledger have microsecond precision.
  const micros = Math.round(acc.workflowMs * 1000) +
    Math.round(row.workflowMs * 1000);
  if (!Number.isSafeInteger(micros)) throw new Error("Timing overflow");
  acc.workflowMs = micros / 1000;
}

function aggregate(rows: Row[], pairs: number[][]) {
  const first = lookup(rows, pairs[0][0]);
  const empty = {
    calls: 0,
    cached: 0,
    uncached: 0,
    output: 0,
    total: 0,
    workflowMs: 0,
  };
  const native = { ...empty };
  const swamp = { ...empty };
  let nativeFirst = 0;
  let last = 0;
  for (const [left, right] of pairs) {
    if (left <= last || right <= left) {
      throw new Error("Use unique snapshot indices in chronological order");
    }
    last = right;
    const a = lookup(rows, left);
    const b = lookup(rows, right);
    if (a.engine === b.engine) throw new Error("Select one run per engine");
    for (const row of [a, b]) {
      if (
        row.version !== first.version || row.definition !== first.definition ||
        row.scenario !== first.scenario
      ) {
        throw new Error("Mixed versions or scenarios at index " + row.index);
      }
      if (row.gaps || row.status === "INCOMPLETE") {
        throw new Error("Incomplete report at index " + row.index);
      }
      if (
        (row.scenario === "cml" || row.scenario === "mcp") &&
        (!row.hasBaseline || !row.observedDigest)
      ) {
        throw new Error("Missing live baseline or BGP at index " + row.index);
      }
      const counts = Object.values(row.providers);
      if (
        JSON.stringify(row.providers) !== JSON.stringify(first.providers) ||
        (row.scenario !== "ops" &&
          (row.scenario === "mcp" ? counts.includes(0) : counts.some(Boolean)))
      ) {
        throw new Error("Inconsistent provider calls at index " + row.index);
      }
    }
    // Compare by role. Independent reads may finish in a different order.
    const outcomes = (row: Row) =>
      row.steps.map((s) => s.role + ":" + s.state).sort().join(",");
    if (
      a.resultDigest !== b.resultDigest ||
      a.observedDigest !== b.observedDigest ||
      a.guard !== b.guard || a.status !== b.status || a.alerts !== b.alerts ||
      outcomes(a) !== outcomes(b)
    ) {
      throw new Error(
        "Mismatched results or steps at indices " + left + ", " + right,
      );
    }
    if (a.engine === "native") nativeFirst++;
    addRun(native, a.engine === "native" ? a : b);
    addRun(swamp, a.engine === "swamp" ? a : b);
  }
  return benchmark.parse({
    pairs,
    pairCount: pairs.length,
    scenario: first.scenario,
    version: first.version,
    nativeFirst,
    swampFirst: pairs.length - nativeFirst,
    native,
    swamp,
    swampMinusNative: {
      calls: swamp.calls - native.calls,
      cached: swamp.cached - native.cached,
      uncached: swamp.uncached - native.uncached,
      output: swamp.output - native.output,
      total: swamp.total - native.total,
      workflowMs: Number((swamp.workflowMs - native.workflowMs).toFixed(3)),
    },
  });
}

async function save(
  context: Record<string, unknown>,
  method: string,
  data: Record<string, unknown>,
) {
  const write = context.writeResource as (
    spec: string,
    name: string,
    data: Record<string, unknown>,
  ) => Promise<{ name: string }>;
  const handle = await write(method, method, data);
  return { dataHandles: [handle] };
}

const pageArgs = z.object({ page: index.optional() }).strict();
const itemArgs = z.object({ index }).strict();
const pairArgs = z.object({ left: index, right: index }).strict();
const retention = { lifetime: "infinite" as const, garbageCollection: 1 };

export const behavior = {
  type: "@calcuttin/netclaw-evidence",
  version: "2026.12.31.6",
  globalArguments: z.object({}),
  resources: {
    history: {
      description: "Completed runs ordered by snapshot index",
      schema: history,
      ...retention,
    },
    result: {
      description: "Verified health metrics, guard outcome and usage",
      schema: detail,
      ...retention,
    },
    compare: {
      description: "One pair of runs with conditional descriptive deltas",
      schema: comparison,
      ...retention,
    },
    benchmark: {
      description: "Matched totals for explicitly selected pairs",
      schema: benchmark,
      ...retention,
    },
  },
  methods: {
    history: {
      description: "Review ten completed runs per page",
      arguments: pageArgs,
      execute(args: unknown, context: Record<string, unknown>) {
        const all = runs();
        const page = pageArgs.parse(args).page ?? 1;
        const pages = Math.ceil(all.length / 10);
        if (page > pages) throw new Error("Unknown history page");
        const rows = all.slice((page - 1) * 10, page * 10).map(brief);
        return save(context, "history", {
          page,
          pages,
          rows,
          total: all.length,
        });
      },
    },
    result: {
      description: "Review one run by detached snapshot index",
      arguments: itemArgs,
      execute(args: unknown, context: Record<string, unknown>) {
        const row = lookup(runs(), itemArgs.parse(args).index);
        return save(context, "result", row);
      },
    },
    compare: {
      description: "Compare one native and one Swamp run in either order",
      arguments: pairArgs,
      execute(args: unknown, context: Record<string, unknown>) {
        const { left, right } = pairArgs.parse(args);
        const all = runs();
        const result = compare(lookup(all, left), lookup(all, right));
        return save(context, "compare", result);
      },
    },
    benchmark: {
      description: "Aggregate 1 to 50 chronological native and Swamp pairs",
      arguments: batchArgs,
      execute(args: unknown, context: Record<string, unknown>) {
        const { pairs } = batchArgs.parse(args);
        return save(context, "benchmark", aggregate(runs(), pairs));
      },
    },
  },
};
