// Local Linux bridge. The dispatcher owns all operation arguments and evidence.
import { z } from "npm:zod@4";

const request = z.object({
  runRef: z.uuidv4(),
  step: z.string().regex(/^[a-z][a-z0-9-]{0,31}$/),
}).strict();

const response = request.extend({
  exception: z.boolean(),
  ready: z.boolean().optional(),
});

async function dispatch(input: z.infer<typeof request>) {
  const socket = await Deno.connect({
    transport: "unix",
    path: "/tmp/nc-" + input.runRef + "/step.sock",
  });
  try {
    const bytes = new TextEncoder().encode(JSON.stringify(input) + "\n");
    let sent = 0;
    while (sent < bytes.length) {
      sent += await socket.write(bytes.subarray(sent));
    }
    const reply = new Uint8Array(512);
    let size = 0;
    while (size < reply.length) {
      const n = await socket.read(reply.subarray(size));
      if (n === null) break;
      size += n;
      if (reply[size - 1] === 10) break;
    }
    const data = response.parse(
      JSON.parse(new TextDecoder().decode(reply.subarray(0, size))),
    );
    if (data.runRef !== input.runRef || data.step !== input.step) {
      throw new Error("Mismatched NetClaw dispatch response");
    }
    return data;
  } finally {
    socket.close();
  }
}

export const behavior = {
  type: "@calcuttin/netclaw",
  version: "2026.12.31.4",
  globalArguments: z.object({}),
  resources: {
    result: {
      description: "Run-local acknowledgement and branch flags",
      schema: response,
      lifetime: "infinite" as const,
      garbageCollection: 1,
    },
  },
  methods: {
    execute: {
      description: "Execute one authorized NetClaw step",
      arguments: request,
      execute: async (args: unknown, context: Record<string, unknown>) => {
        const input = request.parse(args);
        const data = await dispatch(input);
        const write = context.writeResource as (
          spec: string,
          name: string,
          data: Record<string, unknown>,
        ) => Promise<{ name: string }>;
        const handle = await write("result", "step-" + input.step, data);
        return { dataHandles: [handle] };
      },
    },
  },
};
