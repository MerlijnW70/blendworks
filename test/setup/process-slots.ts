import { vi } from "vitest";
import { HELD_VARIABLE, type Slot } from "../../scripts/lib/slots.js";
import { withThreadArguments } from "./cpu-quota.js";
import { isBlenderCommand, takeSlot, untilProcessExits, whileProcessRuns, whileProcessRunsSync } from "./slot.js";

function withHeldSlot(rest: unknown[]): unknown[] {
  return rest.map((item, at) => {
    if (at === 0 || item === null || typeof item !== "object" || !("env" in item)) return item;
    const options = item as { env?: NodeJS.ProcessEnv };
    return options.env === undefined ? item : { ...options, env: { ...options.env, [HELD_VARIABLE]: process.env[HELD_VARIABLE] } };
  });
}

vi.mock("node:child_process", async (importOriginal) => {
  const original = await importOriginal<typeof import("node:child_process")>();
  const slotted = <Run extends (command: string, ...rest: never[]) => unknown>(run: Run): Run =>
    ((command: string, ...rest: never[]) => {
      if (!isBlenderCommand(command)) return run(command, ...rest);
      const [args, ...others] = rest as unknown[];
      const threaded = (Array.isArray(args) ? [withThreadArguments(args as string[]), ...others] : [withThreadArguments([]), ...rest]) as never[];
      return whileProcessRunsSync(() => run(command, ...(withHeldSlot(threaded as unknown[]) as never[])));
    }) as Run;
  return { ...original, execFileSync: slotted(original.execFileSync), spawnSync: slotted(original.spawnSync) };
});

vi.mock("../../src/session.js", async (importOriginal) => {
  const original = await importOriginal<typeof import("../../src/session.js")>();
  return {
    ...original,
    startSession: (options?: Parameters<typeof original.startSession>[0]) => untilProcessExits(() => original.startSession(options), (session) => session.exited),
  };
});

vi.mock("../../src/judge/sandbox.js", async (importOriginal) => {
  const original = await importOriginal<typeof import("../../src/judge/sandbox.js")>();
  return { ...original, runSandboxed: (...args: Parameters<typeof original.runSandboxed>) => whileProcessRuns(() => original.runSandboxed(...args)) };
});

vi.mock("@modelcontextprotocol/sdk/client/stdio.js", async (importOriginal) => {
  const original = await importOriginal<typeof import("@modelcontextprotocol/sdk/client/stdio.js")>();
  class SlottedStdioTransport extends original.StdioClientTransport {
    private readonly startsBlender: boolean;
    private slot: Slot | undefined;

    constructor(server: ConstructorParameters<typeof original.StdioClientTransport>[0]) {
      super(server);
      this.startsBlender = server.env?.["BLENDER"] !== undefined;
    }

    override async start(): Promise<void> {
      if (this.startsBlender) this.slot = await takeSlot("lasting");
      try {
        await super.start();
      } catch (error) {
        this.slot?.release();
        throw error;
      }
    }

    override async close(): Promise<void> {
      try {
        await super.close();
      } finally {
        this.slot?.release();
      }
    }
  }
  return { ...original, StdioClientTransport: SlottedStdioTransport };
});
