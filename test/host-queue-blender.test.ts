import { type ChildProcess, spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { acquireGpuSlot } from "../scripts/lib/gpu-slots.js";
import { queueLines } from "../scripts/lib/queue-report.js";
import { acquireSlot, GPU_POOL, HELD_VARIABLE, slotHolders, SlotWaitTimeout, waitingTickets } from "../scripts/lib/slots.js";
import { useBlenderSlot, whileProcessRuns } from "./setup/slot.js";
import { waitFor } from "./setup/wait-for.js";
import { workBudget } from "./setup/work-clock.js";
import { scratch } from "./tooling/probes.js";

useBlenderSlot();

const PROBE = resolve("test", "setup", "host_queue_probe.py");
const LABEL = "blender host_queue_probe.py";

function startProbe(mode: "hold" | "gpu", slots: string, marker: string, jobs: string): { child: ChildProcess; exited: Promise<number | null> } {
  const env: NodeJS.ProcessEnv = { ...process.env, BLENDWORKS_SLOTS_DIR: slots, BLENDWORKS_JOBS: jobs, BLENDWORKS_GPU_JOBS: "1" };
  delete env[HELD_VARIABLE];
  const child = spawn(blenderPath(), ["--background", "--factory-startup", "--threads", "1", "--python-exit-code", "1", "--python", PROBE, "--", mode, marker], { env, stdio: "ignore", windowsHide: true });
  const exited = new Promise<number | null>((done) => child.on("close", done));
  return { child, exited };
}

describe("Blender run straight from a script", workBudget(240_000), () => {
  it("takes a machine slot from the bridge side that blocks a Node request, and frees it when that Blender is killed", async () => {
    await whileProcessRuns(async () => {
      const slots = scratch("bridge-slot");
      const root = scratch("bridge-slot-cache");
      const marker = join(slots, "held.txt");
      const probe = startProbe("hold", slots, marker, "1");
      try {
        await waitFor(() => existsSync(marker), { timeoutMs: 120_000, description: "the script to hold its slot" });
        const holders = slotHolders(slots);
        expect(holders.map((holder) => holder.pid)).toEqual([probe.child.pid]);
        expect(holders[0]?.label).toBe(LABEL);
        expect(queueLines(slots).some((line) => line.includes(`pid ${probe.child.pid}`) && line.includes(LABEL))).toBe(true);
        await expect(acquireSlot({ directory: slots, root, jobs: 1, pollMs: 20, timeoutMs: 1_500, label: "node request" })).rejects.toBeInstanceOf(SlotWaitTimeout);
        const waiting = acquireSlot({ directory: slots, root, jobs: 1, pollMs: 20, timeoutMs: 60_000, label: "node request after the kill" });
        probe.child.kill();
        await probe.exited;
        const slot = await waiting;
        expect(slotHolders(slots).map((holder) => holder.pid)).toEqual([process.pid]);
        slot.release();
      } finally {
        probe.child.kill();
      }
    });
  });

  it("makes a GPU render wait for the GPU slot while a CPU Blender process runs beside it", async () => {
    await whileProcessRuns(async () => {
      const slots = scratch("gpu-slot");
      const root = scratch("gpu-slot-cache");
      const marker = join(slots, "result.json");
      const gpu = await acquireGpuSlot({ directory: slots, root, jobs: 1, label: "another GPU render" });
      const probe = startProbe("gpu", slots, marker, "2");
      try {
        await waitFor(() => waitingTickets(slots, GPU_POOL).some((ticket) => ticket.pid === probe.child.pid), { timeoutMs: 120_000, description: "the render in the GPU queue" });
        expect(slotHolders(slots).map((holder) => holder.pid)).toEqual([probe.child.pid]);
        const cpu = await acquireSlot({ directory: slots, root, jobs: 2, pollMs: 20, timeoutMs: 5_000, label: "CPU Blender process" });
        await new Promise((done) => setTimeout(done, 1_000));
        expect(existsSync(marker)).toBe(false);
        expect(waitingTickets(slots, GPU_POOL).map((ticket) => ticket.pid)).toEqual([probe.child.pid]);
        gpu.release();
        expect(await probe.exited).toBe(0);
        cpu.release();
        const result = JSON.parse(readFileSync(marker, "utf8")) as { device: { gpu_wait_seconds?: number } };
        expect(result.device.gpu_wait_seconds).toBeGreaterThanOrEqual(1);
      } finally {
        gpu.release();
        probe.child.kill();
      }
    });
  });
});
