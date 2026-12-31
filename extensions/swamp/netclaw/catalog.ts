// Staged by scripts/workflow_studio/swamp_catalog.py. No file or broker access.
import { z } from "npm:zod@4";

// deno-fmt-ignore
const embedded = "NETCLAW_CATALOG_SNAPSHOT";
const source = z.enum(["fixture", "cml", "mcp"]);
const key = z.string().regex(/^[a-z0-9][a-z0-9-]{0,95}$/);
const provider = z.string().regex(/^[a-z0-9][a-zA-Z0-9_-]{0,95}$/);
const digest = z.string().regex(/^[a-f0-9]{64}$/);
const operation = z.object({
  operation: z.string(),
  source,
  output: key,
  provider,
  tools: z.array(provider),
}).strict();
const skill = z.object({
  id: key,
  sha256: digest,
  description: z.string().min(1).max(4096),
  availability: z.enum(["supported", "external"]),
  components: z.array(provider),
  servers: z.array(provider),
  operations: z.array(operation),
  blocker: z.string(),
}).strict();
const snapshot = z.object({ skills: z.array(skill).min(1), digest }).strict();
const count = z.number().int().nonnegative();
const stats = z.object({
  matched: count,
  bound: count,
  draftOnly: count,
  external: count,
  fixture: count,
  cml: count,
  mcp: count,
}).strict();
const result = z.object({
  digest,
  scope: z.string(),
  stats,
  page: count,
  pages: count,
  skills: z.array(skill).max(10),
}).strict();

const filters = z.object({
  term: z.string().trim().min(1).max(80).optional(),
  server: provider.optional(),
  component: provider.optional(),
  source: source.optional(),
  status: z.enum(["bound", "draft-only", "external"]).optional(),
  page: z.number().int().min(1).max(999).optional(),
}).strict();
const lookup = z.object({ skill: key }).strict();
const empty = z.object({}).strict();
const selection = z.object({ skills: z.array(key).min(1).max(16) }).strict();
const availability = z.object({
  source,
  compatible: z.boolean(),
  operations: z.array(operation),
  unboundSkills: z.array(key),
  missingReads: z.array(z.string()),
}).strict();
const comparison = selection.extend({
  digest,
  scope: z.string(),
  sources: z.array(availability),
});
const threshold = z.number().int().min(0).max(100);
const selector = z.string().regex(
  /^[a-z0-9][a-z0-9-]{0,95}(?:\.[a-z0-9][a-z0-9-]{0,95})?$/,
);
const request = z.object({
  source,
  operations: z.array(selector).min(1).max(14),
  threshold: threshold.optional(),
}).strict();
const proposal = z.object({
  digest,
  source,
  scope: z.string(),
  compatible: z.boolean(),
  threshold: threshold.nullable(),
  blockers: z.array(z.string()),
  tokens: z.array(z.string()).max(16),
}).strict();

function inventory() {
  if (!embedded.startsWith("{")) {
    throw new Error("Stage the catalog behavior using swamp_catalog.py");
  }
  return snapshot.parse(JSON.parse(embedded));
}

function requiredReads(profile: z.infer<typeof source>, kinds: Set<string>) {
  return profile === "fixture"
    ? (kinds.size ? [] : ["any fixture read"])
    : ["nodes", "peers"].filter((kind) => !kinds.has(kind));
}

function compare(skills: string[]) {
  const data = inventory();
  if (new Set(skills).size !== skills.length) {
    throw new Error("Use distinct skill IDs");
  }
  const rows = skills.map((id) => {
    const row = data.skills.find((s) => s.id === id);
    if (!row) throw new Error("Unknown NetClaw skill");
    return row;
  });
  const sources = source.options.map((source) => {
    const unboundSkills: string[] = [];
    const operations = rows.flatMap((row) => {
      const matches = row.operations.filter((op) => op.source === source);
      if (!matches.length) unboundSkills.push(row.id);
      return matches;
    });
    const kinds = new Set(operations.map((op) => op.output));
    kinds.delete("advice");
    const missingReads = requiredReads(source, kinds);
    return {
      source,
      compatible: !unboundSkills.length && !missingReads.length,
      operations,
      unboundSkills,
      missingReads,
    };
  });
  return comparison.parse({
    digest: data.digest,
    scope: "Binding coverage only. Studio validates the graph and access.",
    skills,
    sources,
  });
}

function plan(input: z.infer<typeof request>) {
  const data = inventory();
  const blockers: string[] = [];
  const reads = new Map<string, string>();
  let advice = false;
  for (const [i, id] of input.operations.entries()) {
    const row = data.skills.find((s) => s.id === id.split(".")[0]);
    const position = "Selection " + (i + 1) + " ";
    if (!row) {
      blockers.push(position + "is outside this catalog.");
      continue;
    }
    if (row.id === id) {
      blockers.push(
        row.id + " - " + (row.blocker || "Select an exact operation."),
      );
      continue;
    }
    const op = row.operations.find((op) =>
      op.source === input.source && op.operation === id
    );
    if (!op) {
      blockers.push(position + "has no reviewed binding on this source.");
      continue;
    }
    if (op.operation === "pyats-troubleshoot.explain") {
      if (i !== input.operations.length - 1) {
        blockers.push("Select advice only once, as the final operation.");
      }
      advice = true;
      continue;
    }
    if (reads.has(op.output)) {
      blockers.push(position + "duplicates a read kind.");
      continue;
    }
    reads.set(op.output, op.operation);
  }
  for (const kind of requiredReads(input.source, new Set(reads.keys()))) {
    blockers.push("Missing required read - " + kind + ".");
  }
  const utilization = reads.has("cpu") || reads.has("memory");
  if (input.threshold !== undefined && !utilization) {
    blockers.push("A threshold requires a CPU or memory read.");
  }
  // Studio's shared assessment syntax has a threshold slot even for BGP alone.
  const percent = input.threshold ?? 75;
  const tokens: string[] = [];
  if (!blockers.length) {
    for (const [kind, op] of reads) tokens.push(kind + ":" + op);
    const dependencies = [...reads.keys()].join(",");
    tokens.push("assess:studio.assess:" + dependencies + ":" + percent);
    tokens.push("report:studio.report:assess");
    if (advice) tokens.push("advice:pyats-troubleshoot.explain:report");
  }
  return proposal.parse({
    digest: data.digest,
    source: input.source,
    scope:
      "Offline draft only. Studio must review scope and authorize each run.",
    compatible: blockers.length === 0,
    threshold: utilization ? percent : null,
    blockers,
    tokens,
  });
}

function select(rows: z.infer<typeof skill>[], query: z.infer<typeof filters>) {
  const term = query.term?.toLowerCase();
  return rows.filter((s) => {
    if (query.component && !s.components.includes(query.component)) {
      return false;
    }
    if (query.server && !s.servers.includes(query.server)) return false;
    const selected = query.source;
    if (selected && !s.operations.some((op) => op.source === selected)) {
      return false;
    }
    if (query.status === "bound" && !s.operations.length) return false;
    if (query.status === "draft-only" && s.operations.length) return false;
    if (query.status === "external" && s.availability !== "external") {
      return false;
    }
    const fields = [
      s.id,
      s.description,
      ...s.components,
      ...s.servers,
      ...s.operations.flatMap((op) => [op.operation, op.provider, ...op.tools]),
    ];
    return !term || fields.some((text) => text.toLowerCase().includes(term));
  });
}

function answer(
  context: Record<string, unknown>,
  method: "coverage" | "search" | "describe",
  query: z.infer<typeof filters> = {},
  exact?: string,
) {
  const data = inventory();
  const rows = exact
    ? data.skills.filter((s) => s.id === exact)
    : select(data.skills, query);
  if (exact && rows.length !== 1) throw new Error("Unknown NetClaw skill");
  const pages = Math.ceil(rows.length / 10);
  const page = query.page ?? 1;
  if (page > Math.max(1, pages)) throw new Error("Page outside search results");
  const bound = rows.filter((s) => s.operations.length > 0).length;
  const countSource = (source: string) =>
    rows.filter((s) => s.operations.some((op) => op.source === source)).length;
  const payload = result.parse({
    digest: data.digest,
    scope: "Catalog only. Runtime access and provider health are unchecked.",
    stats: {
      matched: rows.length,
      bound,
      draftOnly: rows.length - bound,
      external: rows.filter((s) => s.availability === "external").length,
      fixture: countSource("fixture"),
      cml: countSource("cml"),
      mcp: countSource("mcp"),
    },
    pages: method === "coverage" ? 0 : pages,
    page: method === "coverage" ? 0 : page,
    skills: method === "coverage" ? [] : rows.slice((page - 1) * 10, page * 10),
  });
  return save(context, "catalog", method, payload);
}

async function save(
  context: Record<string, unknown>,
  spec: string,
  method: string,
  payload: Record<string, unknown>,
) {
  const write = context.writeResource as (
    spec: string,
    name: string,
    data: Record<string, unknown>,
  ) => Promise<{ name: string }>;
  const handle = await write(spec, method, payload);
  return { dataHandles: [handle] };
}

export const behavior = {
  type: "@calcuttin/netclaw-catalog",
  version: "2026.12.31.2",
  globalArguments: z.object({}),
  resources: {
    catalog: {
      description: "NetClaw skill inventory and source-specific bindings",
      schema: result,
      lifetime: "infinite" as const,
      garbageCollection: 1,
    },
    comparison: {
      description: "Binding coverage for the selected skills by source",
      schema: comparison,
      lifetime: "infinite" as const,
      garbageCollection: 1,
    },
    plan: {
      description: "Studio draft step tokens or a list of binding blockers",
      schema: proposal,
      lifetime: "infinite" as const,
      garbageCollection: 1,
    },
  },
  methods: {
    coverage: {
      description: "Count skills with reviewed operations and blocked skills",
      arguments: empty,
      execute(args: unknown, context: Record<string, unknown>) {
        empty.parse(args);
        return answer(context, "coverage");
      },
    },
    search: {
      description: "Filter the catalog and return up to ten skills per page",
      arguments: filters,
      execute(args: unknown, context: Record<string, unknown>) {
        return answer(context, "search", filters.parse(args));
      },
    },
    describe: {
      description: "Show one skill's prerequisites, operations and blockers",
      arguments: lookup,
      execute(args: unknown, context: Record<string, unknown>) {
        return answer(context, "describe", {}, lookup.parse(args).skill);
      },
    },
    compare: {
      description: "Check selected skills across fixture, CML and MCP sources",
      arguments: selection,
      execute(args: unknown, context: Record<string, unknown>) {
        const result = compare(selection.parse(args).skills);
        return save(context, "comparison", "compare", result);
      },
    },
    plan: {
      description: "Draft ordered Studio steps without running any operation",
      arguments: request,
      execute(args: unknown, context: Record<string, unknown>) {
        return save(context, "plan", "plan", plan(request.parse(args)));
      },
    },
  },
};
