import { randomUUID } from "node:crypto";
import { readFileSync, statSync, unlinkSync, writeFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";
import { STALE_AFTER_MS, trackHeartbeat, untrackHeartbeat } from "./heartbeat.js";

const UNREADABLE_GRACE_MS = 5_000;
const RECLAIM_GRACE_MS = 10_000;
const BUSY_CODES = new Set(["EEXIST", "EPERM", "EACCES", "EBUSY"]);
const SHARING_CODES = new Set(["EPERM", "EACCES", "EBUSY"]);
const REMOVE_BUDGET_MS = 5_000;
const REMOVE_FIRST_DELAY_MS = 5;
const REMOVE_CEILING_MS = 250;
const PAUSE_CELL = new Int32Array(new SharedArrayBuffer(4));

export type RemoveOptions = { budgetMs?: number; warn?: (message: string) => void };

function warnOnStderr(message: string): void {
  process.stderr.write(`${message}
`);
}

export function removeLockFile(path: string, options: RemoveOptions = {}): boolean {
  const budgetMs = options.budgetMs ?? REMOVE_BUDGET_MS;
  const started = performance.now();
  let delay = REMOVE_FIRST_DELAY_MS;
  for (;;) {
    try {
      unlinkSync(path);
      return true;
    } catch (error) {
      const code = (error as NodeJS.ErrnoException).code ?? "";
      if (code === "ENOENT") return true;
      const waited = performance.now() - started;
      if (!SHARING_CODES.has(code) || waited >= budgetMs) {
        (options.warn ?? warnOnStderr)(`could not remove the lock file ${path} after ${Math.round(waited)} ms: ${code || (error as Error).message}; it is left for the stale-lock check to reclaim`);
        return false;
      }
      Atomics.wait(PAUSE_CELL, 0, 0, Math.min(delay, Math.max(1, budgetMs - waited)));
      delay = Math.min(REMOVE_CEILING_MS, delay * 2);
    }
  }
}

export type Owner = { pid: number; token: string; since: number; file?: string; needMb?: number; stage?: string; checkout?: string; cache?: string; label?: string };

export type OwnerDetails = Pick<Owner, "file" | "needMb" | "stage" | "checkout" | "cache" | "label">;

const TEXT_FIELDS = ["file", "stage", "checkout", "cache", "label"] as const;

export type FileLock = { path: string; token: string; release(): boolean };

export type WaitObserver = { waiting(): void; waited(waitedMs: number): void };

const waitObservers = new Set<WaitObserver>();

export function observeWaits(observer: WaitObserver): () => void {
  waitObservers.add(observer);
  return () => waitObservers.delete(observer);
}

export function waitStarted(): () => number {
  const started = performance.now();
  for (const observer of waitObservers) observer.waiting();
  return () => {
    const waitedMs = performance.now() - started;
    for (const observer of waitObservers) observer.waited(waitedMs);
    return waitedMs;
  };
}

export function processAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    return (error as NodeJS.ErrnoException).code === "EPERM";
  }
}

export function readOwner(path: string): Owner | "unreadable" | undefined {
  let text: string;
  try {
    text = readFileSync(path, "utf8");
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") return undefined;
    return "unreadable";
  }
  try {
    const parsed = JSON.parse(text) as Partial<Owner>;
    if (typeof parsed.pid === "number" && typeof parsed.token === "string") {
      const owner: Owner = { pid: parsed.pid, token: parsed.token, since: typeof parsed.since === "number" ? parsed.since : 0 };
      for (const field of TEXT_FIELDS) if (typeof parsed[field] === "string") owner[field] = parsed[field];
      if (typeof parsed.needMb === "number") owner.needMb = parsed.needMb;
      return owner;
    }
  } catch {
    return "unreadable";
  }
  return "unreadable";
}

export function ageMs(path: string): number {
  try {
    return Date.now() - statSync(path).mtimeMs;
  } catch {
    return 0;
  }
}

function createExclusive(path: string, owner: Owner): boolean {
  try {
    writeFileSync(path, JSON.stringify(owner), { flag: "wx" });
    return true;
  } catch (error) {
    if (BUSY_CODES.has((error as NodeJS.ErrnoException).code ?? "")) return false;
    throw error;
  }
}

function removeIfOwned(path: string, token: string): void {
  const owner = readOwner(path);
  if (owner !== undefined && owner !== "unreadable" && owner.token === token) removeLockFile(path);
}

export function fresh(path: string): boolean {
  return ageMs(path) <= STALE_AFTER_MS;
}

export function holderAlive(path: string): boolean {
  const owner = readOwner(path);
  if (owner === undefined) return false;
  if (owner === "unreadable") return ageMs(path) <= UNREADABLE_GRACE_MS;
  return processAlive(owner.pid) && fresh(path);
}

function isStale(path: string): boolean {
  return readOwner(path) !== undefined && !holderAlive(path);
}

function reclaimStale(path: string): void {
  const guard = `${path}.reclaim`;
  const mine: Owner = { pid: process.pid, token: randomUUID(), since: Date.now() };
  if (!createExclusive(guard, mine)) {
    if (ageMs(guard) > RECLAIM_GRACE_MS) removeLockFile(guard);
    return;
  }
  try {
    if (isStale(path)) removeLockFile(path);
  } finally {
    removeIfOwned(guard, mine.token);
  }
}

const held = new Set<FileLock>();
let exitHookInstalled = false;

function installExitHook(): void {
  if (exitHookInstalled) return;
  exitHookInstalled = true;
  process.on("exit", () => {
    for (const lock of [...held]) lock.release();
  });
}

export function tryLock(path: string, details: OwnerDetails = {}): FileLock | undefined {
  const owner: Owner = { pid: process.pid, token: randomUUID(), since: Date.now(), ...details };
  if (!createExclusive(path, owner)) {
    if (isStale(path)) reclaimStale(path);
    return undefined;
  }
  installExitHook();
  trackHeartbeat(path);
  const lock: FileLock = {
    path,
    token: owner.token,
    release() {
      if (!held.delete(lock)) return false;
      untrackHeartbeat(path);
      removeIfOwned(path, owner.token);
      return true;
    },
  };
  held.add(lock);
  return lock;
}

export async function lockFile(path: string, options: { timeoutMs?: number; pollMs?: number } = {}): Promise<FileLock> {
  const immediate = tryLock(path);
  if (immediate !== undefined) return immediate;
  const deadline = Date.now() + (options.timeoutMs ?? 30 * 60_000);
  const done = waitStarted();
  try {
    for (;;) {
      await sleep(options.pollMs ?? 40);
      const lock = tryLock(path);
      if (lock !== undefined) return lock;
      if (Date.now() > deadline) throw new Error(`timed out waiting, not working: waited for the lock ${path}`);
    }
  } finally {
    done();
  }
}
