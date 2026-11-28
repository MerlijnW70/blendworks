import { type ChildProcess, spawn } from "node:child_process";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { removeLockFile, tryLock } from "../../scripts/lib/locks.js";
import { joinQueue, leaveQueue, queueDirectory } from "../../scripts/lib/slot-queue.js";
import { MACHINE_POOL } from "../../scripts/lib/slot-holders.js";
import { scratch } from "./probes.js";

const WINDOWS = process.platform === "win32";
const holders: ChildProcess[] = [];

afterEach(() => {
  for (const child of holders.splice(0)) child.kill();
});

function holdOpen(path: string, holdMs: number): Promise<{ closed: Promise<void> }> {
  const script = `$f = [System.IO.File]::Open('${path.replace(/'/g, "''")}', 'Open', 'Read', 'ReadWrite'); [Console]::Out.WriteLine('open'); [Console]::Out.Flush(); Start-Sleep -Milliseconds ${holdMs}; $f.Close()`;
  const child = spawn("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", script], { stdio: ["ignore", "pipe", "ignore"], windowsHide: true });
  holders.push(child);
  const closed = new Promise<void>((done) => child.on("close", () => done()));
  return new Promise((done, fail) => {
    child.stdout?.on("data", (chunk: Buffer) => {
      if (chunk.toString().includes("open")) done({ closed });
    });
    child.on("error", fail);
    child.on("close", (code) => fail(new Error(`the holder exited with ${code} before it opened ${path}`)));
  });
}

describe.skipIf(!WINDOWS)("lock files that another process holds open on Windows", { timeout: 60_000 }, () => {
  it("are released once the other process lets go, instead of failing with EPERM", async () => {
    const folder = scratch("lock-sharing");
    const path = join(folder, "memory.lock");
    const lock = tryLock(path);
    expect(lock).toBeDefined();
    const { closed } = await holdOpen(path, 800);
    expect(() => lock?.release()).not.toThrow();
    expect(existsSync(path)).toBe(false);
    await closed;
  });

  it("leave a queue ticket behind no longer than the other process holds it", async () => {
    const folder = scratch("ticket-sharing");
    const ticket = joinQueue(folder, MACHINE_POOL, { label: "held ticket" });
    const path = join(queueDirectory(folder, MACHINE_POOL), ticket);
    const { closed } = await holdOpen(path, 800);
    leaveQueue(folder, MACHINE_POOL, ticket);
    expect(existsSync(path)).toBe(false);
    await closed;
  });

  it("name the file and the error when the retry bound runs out, without throwing", async () => {
    const folder = scratch("lock-bound");
    mkdirSync(folder, { recursive: true });
    const path = join(folder, "slot-0.lock");
    writeFileSync(path, "{}");
    const { closed } = await holdOpen(path, 4_000);
    const warnings: string[] = [];
    let removed = true;
    expect(() => {
      removed = removeLockFile(path, { budgetMs: 300, warn: (message) => warnings.push(message) });
    }).not.toThrow();
    expect(removed).toBe(false);
    expect(warnings).toHaveLength(1);
    expect(warnings[0]).toContain(path);
    expect(warnings[0]).toMatch(/EPERM|EBUSY|EACCES/);
    await closed;
    expect(removeLockFile(path)).toBe(true);
  });
});
