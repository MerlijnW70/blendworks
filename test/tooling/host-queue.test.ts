import { spawn, spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { acquireGpuSlot, gpuJobs } from "../../scripts/lib/gpu-slots.js";
import { machineSlotsDirectory } from "../../scripts/lib/paths.js";
import { queueLines } from "../../scripts/lib/queue-report.js";
import { acquireSlot, chosenSlotsDirectory, GPU_POOL, HELD_VARIABLE, type Slot, waitingTickets } from "../../scripts/lib/slots.js";
import { waitFor } from "../setup/wait-for.js";
import { intervals, maxOverlap, scratch } from "./probes.js";

const held: Slot[] = [];

afterEach(() => {
  for (const slot of held.splice(0)) slot.release();
});

function checkout(name: string): { root: string; cache: string } {
  const root = scratch(`checkout-${name}`);
  const cache = join(root, ".cache");
  mkdirSync(cache, { recursive: true });
  return { root, cache };
}

function probe(env: NodeJS.ProcessEnv, args: string[]): Promise<number | null> {
  return new Promise((done, fail) => {
    const child = spawn(process.execPath, ["--import", "tsx", resolve("test", "setup", "checkout-probe.ts"), ...args], { env, stdio: "ignore", windowsHide: true });
    child.on("error", fail);
    child.on("close", done);
  });
}

function deadPid(): number {
  const child = spawnSync(process.execPath, ["-e", "process.stdout.write(String(process.pid))"], { encoding: "utf8" });
  return Number(child.stdout);
}

describe("the machine-wide queue", { timeout: 60_000 }, () => {
  it("finds one per-user folder for every checkout, overridable, and never inside a cache", () => {
    expect(machineSlotsDirectory({ LOCALAPPDATA: "C:\\Users\\me\\AppData\\Local" }, "win32", "C:\\Users\\me")).toBe(join("C:\\Users\\me\\AppData\\Local", "blendworks", "slots"));
    expect(machineSlotsDirectory({ BLENDWORKS_CACHE: "/repo/.cache" }, "linux", "/home/me")).toBe(join("/home/me", ".cache", "blendworks", "slots"));
    expect(machineSlotsDirectory({ BLENDWORKS_SLOTS_DIR: "/shared/slots" }, "linux", "/home/me")).toBe(resolve("/shared/slots"));
    const shared = scratch("chosen");
    const saved = { slots: process.env["BLENDWORKS_SLOTS_DIR"], cache: process.env["BLENDWORKS_CACHE"] };
    process.env["BLENDWORKS_SLOTS_DIR"] = shared;
    process.env["BLENDWORKS_CACHE"] = scratch("chosen-cache");
    try {
      expect(chosenSlotsDirectory()).toBe(shared);
    } finally {
      for (const [name, value] of [["BLENDWORKS_SLOTS_DIR", saved.slots], ["BLENDWORKS_CACHE", saved.cache]] as const) {
        if (value === undefined) delete process.env[name];
        else process.env[name] = value;
      }
    }
  });

  it("gives two checkouts one slot pool, so the third request waits when BLENDWORKS_JOBS=2", async () => {
    const shared = scratch("shared-slots");
    const log = join(shared, "log.txt");
    writeFileSync(log, "");
    const [a, b] = [checkout("a"), checkout("b")];
    const env = (side: { root: string; cache: string }) => ({ ...process.env, BLENDWORKS_SLOTS_DIR: shared, BLENDWORKS_CACHE: side.cache, BLENDWORKS_JOBS: "2", [HELD_VARIABLE]: "" });
    const codes = await Promise.all([probe(env(a), [a.root, "a1", "700", log]), probe(env(b), [b.root, "b1", "700", log]), probe(env(a), [a.root, "a2", "700", log])]);
    expect(codes).toEqual([0, 0, 0]);
    const lines = readFileSync(log, "utf8").split("\n").filter((line) => line.startsWith("start "));
    expect(lines.every((line) => line.endsWith(` ${shared}`))).toBe(true);
    const runs = intervals(log);
    expect(runs).toHaveLength(3);
    expect(maxOverlap(runs)).toBe(2);
    const [first, second, third] = [...runs].sort((x, y) => x.start - y.start);
    expect(third?.start).toBeGreaterThanOrEqual(Math.min(first?.end ?? 0, second?.end ?? 0));
  });

  it("frees a slot that a dead holder in another checkout left behind", async () => {
    const shared = scratch("dead-holder");
    writeFileSync(join(shared, "slot-0.lock"), JSON.stringify({ pid: deadPid(), token: "crashed", since: Date.now(), checkout: "/elsewhere/blendworks", label: "a crashed check" }));
    const slot = await acquireSlot({ directory: shared, root: checkout("live").cache, checkout: "/here/blendworks", jobs: 1, pollMs: 5, timeoutMs: 20_000 });
    held.push(slot);
    expect(slot.index).toBe(0);
    expect(JSON.parse(readFileSync(join(shared, "slot-0.lock"), "utf8"))).toMatchObject({ pid: process.pid, checkout: "/here/blendworks" });
  });

  it("lists the holders of every checkout and the waiting requests in order", async () => {
    const shared = scratch("listing");
    const [a, b] = [checkout("list-a"), checkout("list-b")];
    held.push(await acquireSlot({ directory: shared, root: a.cache, checkout: a.root, label: "render terrain", jobs: 2, file: "a.test.ts", needMb: 1 }));
    held.push(await acquireSlot({ directory: shared, root: b.cache, checkout: b.root, label: "bridge tests", jobs: 2, file: "b.test.ts", needMb: 1 }));
    held.push(await acquireGpuSlot({ directory: shared, root: b.cache, checkout: b.root, label: "final render", jobs: 1 }));
    const waiting = acquireSlot({ directory: shared, root: a.cache, checkout: a.root, label: "export test", jobs: 2, pollMs: 5, file: "c.test.ts", needMb: 1 });
    await waitFor(() => queueLines(shared).some((line) => line.includes("export test")), { description: "the waiting request in the listing" });
    const lines = queueLines(shared, () => 321);
    const text = lines.join("\n");
    expect(text).toContain("Blender slots held: 2");
    expect(text).toContain("GPU slots held: 1");
    for (const [side, label] of [[a.root, "render terrain"], [b.root, "bridge tests"], [b.root, "final render"]] as const) {
      expect(lines.some((line) => line.includes(`checkout ${side}`) && line.includes(`label ${label}`) && line.includes(`pid ${process.pid}`) && line.includes("memory 321 MB") && line.includes("since "))).toBe(true);
    }
    expect(lines.find((line) => line.trim().startsWith("1. Blender"))).toContain("export test");
    held.shift()?.release();
    held.push(await waiting);
  });

  it("prints its queue position and the holders while a wait lasts", async () => {
    const shared = scratch("wait-report");
    const root = checkout("report").cache;
    held.push(await acquireSlot({ directory: shared, root, checkout: "/one/blendworks", label: "long render", jobs: 1 }));
    const reports: string[][] = [];
    const waiting = acquireSlot({ directory: shared, root, checkout: "/two/blendworks", label: "waiting test", jobs: 1, pollMs: 5, reportEveryMs: 150, report: (lines) => reports.push(lines) });
    await waitFor(() => reports.length >= 2, { description: "two wait reports" });
    expect(reports[0]?.[0]).toMatch(/^waiting \d+\.\d min for one of 1 Blender slots in .*: position 1 of 1 in the queue, 1 held$/);
    expect(reports[0]?.[1]).toContain("checkout /one/blendworks");
    expect(reports[0]?.[1]).toContain("label long render");
    held.shift()?.release();
    held.push(await waiting);
  });

  it("tells child processes which slot covers them while it is held, and stops when released", async () => {
    const shared = scratch("cover");
    const before = process.env[HELD_VARIABLE];
    const slot = await acquireSlot({ directory: shared, root: checkout("cover").cache, jobs: 1 });
    expect(process.env[HELD_VARIABLE]).toBe(join(shared, "slot-0.lock"));
    const gpu = await acquireGpuSlot({ directory: shared, root: checkout("cover-gpu").cache });
    expect(process.env[HELD_VARIABLE]).toBe(join(shared, "slot-0.lock"));
    gpu.release();
    slot.release();
    expect(process.env[HELD_VARIABLE]).toBe(before);
  });

  it("keeps GPU requests in their own queue, one slot per GPU unless BLENDWORKS_GPU_JOBS says otherwise", async () => {
    expect(gpuJobs({})).toBe(1);
    expect(gpuJobs({}, 2)).toBe(2);
    expect(gpuJobs({ BLENDWORKS_GPU_JOBS: "3" })).toBe(3);
    expect(() => gpuJobs({ BLENDWORKS_GPU_JOBS: "0" })).toThrow(/BLENDWORKS_GPU_JOBS/);
    const shared = scratch("gpu-queue");
    const root = checkout("gpu").cache;
    held.push(await acquireGpuSlot({ directory: shared, root, label: "first render", jobs: 1 }));
    held.push(await acquireSlot({ directory: shared, root, label: "cpu work", jobs: 1, timeoutMs: 2_000 }));
    const second = acquireGpuSlot({ directory: shared, root, label: "second render", jobs: 1, pollMs: 5 });
    await waitFor(() => waitingTickets(shared, GPU_POOL).some((ticket) => ticket.label === "second render"), { description: "the second render in the GPU queue" });
    held.shift()?.release();
    held.push(await second);
  });
});
