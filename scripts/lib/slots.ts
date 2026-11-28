import { mkdirSync, writeFileSync } from "node:fs";
import { join, relative, resolve, sep } from "node:path";
import { blenderJobs } from "../../src/blender.js";
import { type FileLock, tryLock, waitStarted } from "./locks.js";
import { cgroupHeldMb, refusal, type Refusal, fileNeedMb, gateBudgetMb, hardLimitMb, knownPeaks, type Live, type Running } from "./memory.js";
import { cacheRoot, ensureCacheRoot, ensureMachineSlotsDirectory, repoRoot } from "./paths.js";
import { coverChildren, uncoverChildren } from "./slot-cover.js";
import { busySlots, childPath, lockPath, MACHINE_POOL, type Pool, readChild, slotHolders } from "./slot-holders.js";
import { joinQueue, leaveQueue, markHeld, queueDirectory, removeQuietly, ticketsAhead } from "./slot-queue.js";
import { asyncBackoff, syncBackoff, watchChanges } from "./slot-wait.js";
import { WaitReporter, type WaitReport } from "./queue-report.js";
import { currentStage, recordTiming } from "./timings.js";

export { type Holder, slotHolders, GPU_POOL, MACHINE_POOL, type Pool } from "./slot-holders.js";
export { queueDirectory, waitingTickets } from "./slot-queue.js";
export { HELD_VARIABLE } from "./slot-cover.js";

export type SlotOptions = {
  root?: string;
  directory?: string;
  checkout?: string;
  pool?: Pool;
  jobs?: number;
  timeoutMs?: number;
  pollMs?: number;
  label?: string;
  file?: string;
  needMb?: number;
  budgetMb?: number;
  live?: () => Live | undefined;
  reportEveryMs?: number;
  report?: WaitReport;
};

export type Slot = { index: number; waitedMs: number; heldBackMs: number; directory: string; release(): void; attach(pid: number, file?: string, shared?: boolean): void };

const acquisitionObservers = new Set<() => void>();
let labeler: () => string | undefined = () => undefined;

let attempts = 0;

export function slotAttempts(): number {
  return attempts;
}

export function observeAcquisitions(observer: () => void): () => void {
  acquisitionObservers.add(observer);
  return () => acquisitionObservers.delete(observer);
}

export function labelSlotsWith(next: () => string | undefined): void {
  labeler = next;
}

export class SlotWaitTimeout extends Error {
  constructor(
    readonly jobs: number,
    readonly directory: string,
    readonly waitedMs: number,
    readonly label: string,
    title = MACHINE_POOL.title,
  ) {
    super(`timed out waiting, not working: ${label} waited ${(waitedMs / 1000).toFixed(1)} s for one of ${jobs} ${title} slots in ${directory} (stage ${currentStage()})`);
  }
}

export function slotsDirectory(root: string): string {
  return join(root, "slots");
}

export function chosenSlotsDirectory(options: Pick<SlotOptions, "root" | "directory"> = {}): string {
  if (options.directory !== undefined) return options.directory;
  return options.root !== undefined ? slotsDirectory(options.root) : ensureMachineSlotsDirectory();
}

const SLEEP_CELL = new Int32Array(new SharedArrayBuffer(4));

type Request = {
  directory: string;
  pool: Pool;
  jobs: number;
  started: number;
  deadline: number;
  pollMs: number;
  label: string;
  checkout: string;
  cache: string;
  ticket: string;
  file: string;
  needMb: number;
  budgetMb: number;
  heldBackSince: number | undefined;
  heldBackMs: number;
  live: () => Live | undefined;
  refusals: Set<Refusal>;
  reporter: WaitReporter;
};

export function cgroupLive(): Live | undefined {
  const hardMb = hardLimitMb();
  const heldMb = hardMb === undefined ? undefined : cgroupHeldMb();
  return hardMb === undefined || heldMb === undefined ? undefined : { heldMb, hardMb };
}

const EXPECT_GLOBAL = Symbol.for("expect-global");

export function testFileOfCaller(): string | undefined {
  const expectation = (globalThis as Record<symbol, unknown>)[EXPECT_GLOBAL] as { getState?: () => { testPath?: string } } | undefined;
  const path = expectation?.getState?.().testPath;
  return typeof path === "string" && path !== "" ? relative(repoRoot, path).split(sep).join("/") : undefined;
}

function gated(request: Request): boolean {
  return request.pool === MACHINE_POOL;
}

function runningFiles(directory: string): Running[] {
  return slotHolders(directory).flatMap((holder) => (holder.file === undefined ? [] : [{ file: holder.file, needMb: holder.needMb ?? 0 }]));
}

function placeInQueue(request: Request, blocking: boolean): number {
  const { ahead, heldAhead } = ticketsAhead(request.directory, request.pool, request.ticket, blocking ? process.pid : undefined);
  if (!gated(request)) return ahead;
  return heldAhead && !runningFiles(request.directory).some((entry) => entry.file === request.file) ? Number.POSITIVE_INFINITY : ahead;
}

function myTurn(request: Request, blocking: boolean): boolean {
  return placeInQueue(request, blocking) < Math.max(1, request.jobs - busySlots(request.directory, request.jobs, request.pool));
}

function prepare(options: SlotOptions): Request {
  const cache = ensureCacheRoot(options.root ?? cacheRoot());
  const directory = chosenSlotsDirectory(options);
  const pool = options.pool ?? MACHINE_POOL;
  mkdirSync(directory, { recursive: true });
  const started = performance.now();
  const label = options.label ?? labeler() ?? `process ${process.pid}`;
  const known = options.file ?? testFileOfCaller();
  const file = known ?? `unknown file in process ${process.pid}`;
  const needMb = options.needMb ?? fileNeedMb(known, knownPeaks(cache));
  const budgetMb = options.budgetMb ?? gateBudgetMb();
  const checkout = options.checkout ?? repoRoot;
  const ticket = joinQueue(directory, pool, { label, checkout, file });
  const reporter = new WaitReporter(directory, pool, ticket, options.reportEveryMs, options.report);
  return { directory, pool, jobs: options.jobs ?? blenderJobs(), started, deadline: started + (options.timeoutMs ?? 30 * 60_000), pollMs: options.pollMs ?? 40, label, checkout, cache: resolve(cache), ticket, file, needMb, budgetMb, heldBackSince: undefined, heldBackMs: 0, live: options.live ?? cgroupLive, refusals: new Set(), reporter };
}

function memoryFits(request: Request): boolean {
  const refused = refusal(runningFiles(request.directory), { file: request.file, needMb: request.needMb }, request.budgetMb, request.live());
  if (refused !== undefined) request.refusals.add(refused);
  const now = performance.now();
  if (refused === undefined) {
    if (request.heldBackSince !== undefined) request.heldBackMs += now - request.heldBackSince;
    request.heldBackSince = undefined;
    return true;
  }
  if (request.heldBackSince === undefined) {
    request.heldBackSince = now;
    markHeld(request.directory, request.pool, request.ticket, { label: request.label, checkout: request.checkout, file: request.file });
  }
  return false;
}

function attempt(request: Request, blocking = false): Slot | undefined {
  attempts += 1;
  return myTurn(request, blocking) ? takeFree(request) : undefined;
}

export function gateDirectory(directory: string): string {
  const folder = `${directory}-gate`;
  mkdirSync(folder, { recursive: true });
  return folder;
}

function takeFree(request: Request): Slot | undefined {
  if (busySlots(request.directory, request.jobs, request.pool) >= request.jobs) return undefined;
  if (!gated(request)) return lockFreeSlot(request);
  const gate = tryLock(join(gateDirectory(request.directory), "memory.lock"));
  if (gate === undefined) return undefined;
  try {
    if (busySlots(request.directory, request.jobs, request.pool) >= request.jobs) return undefined;
    return memoryFits(request) ? lockFreeSlot(request) : undefined;
  } finally {
    gate.release();
  }
}

function lockFreeSlot(request: Request): Slot | undefined {
  for (let index = 0; index < request.jobs; index += 1) {
    const path = lockPath(request.directory, index, request.pool);
    const lock: FileLock | undefined = tryLock(path, { file: request.file, needMb: request.needMb, stage: currentStage(), checkout: request.checkout, cache: request.cache, label: request.label });
    if (lock !== undefined) return grant(request, index, lock);
  }
  return undefined;
}

function grant(request: Request, index: number, lock: FileLock): Slot {
  const acquired = performance.now();
  const waitedMs = acquired - request.started;
  const stage = currentStage();
  for (const observer of acquisitionObservers) observer();
  const child = childPath(request.directory, index, request.pool);
  const heldBackMs = Math.round(request.heldBackMs);
  const covering = gated(request);
  if (covering) coverChildren(lock.path);
  return {
    index,
    waitedMs,
    heldBackMs,
    directory: request.directory,
    attach: (pid, file, shared) => writeFileSync(child, JSON.stringify({ pid, file: file ?? request.file, token: lock.token, shared: shared === true })),
    release: () => {
      if (readChild(child)?.token === lock.token) removeQuietly(child);
      if (!lock.release()) return;
      if (covering) uncoverChildren(lock.path);
      recordTiming({ kind: "process", stage, label: request.label, waitMs: Math.round(waitedMs), workMs: Math.round(performance.now() - acquired), endedAt: Date.now(), ...(heldBackMs > 0 ? { memoryWaitMs: heldBackMs, memoryReasons: [...request.refusals] } : {}) });
    },
  };
}

function expired(request: Request): SlotWaitTimeout | undefined {
  const now = performance.now();
  return now > request.deadline ? new SlotWaitTimeout(request.jobs, request.directory, now - request.started, request.label, request.pool.title) : undefined;
}

function afterMiss(request: Request): void {
  request.reporter.tick(request.jobs);
  const failure = expired(request);
  if (failure !== undefined) throw failure;
}

export async function acquireSlot(options: SlotOptions = {}): Promise<Slot> {
  const request = prepare(options);
  try {
    const immediate = attempt(request);
    if (immediate !== undefined) return immediate;
    const done = waitStarted();
    const changes = watchChanges([request.directory, queueDirectory(request.directory, request.pool)]);
    const delays = asyncBackoff(request.pollMs);
    try {
      for (;;) {
        await changes.wait(delays.next());
        const slot = attempt(request);
        if (slot !== undefined) return slot;
        afterMiss(request);
      }
    } finally {
      changes.close();
      done();
    }
  } finally {
    leaveQueue(request.directory, request.pool, request.ticket);
  }
}

export function acquireSlotSync(options: SlotOptions = {}): Slot {
  const request = prepare(options);
  try {
    const immediate = attempt(request, true);
    if (immediate !== undefined) return immediate;
    const done = waitStarted();
    const delays = syncBackoff(request.pollMs);
    try {
      for (;;) {
        Atomics.wait(SLEEP_CELL, 0, 0, delays.next());
        const slot = attempt(request, true);
        if (slot !== undefined) return slot;
        afterMiss(request);
      }
    } finally {
      done();
    }
  } finally {
    leaveQueue(request.directory, request.pool, request.ticket);
  }
}

export async function withSlot<T>(task: (slot: Slot) => Promise<T>, options: SlotOptions = {}): Promise<T> {
  const slot = await acquireSlot(options);
  try {
    return await task(slot);
  } finally {
    slot.release();
  }
}

export function withSlotSync<T>(task: (slot: Slot) => T, options: SlotOptions = {}): T {
  const slot = acquireSlotSync(options);
  try {
    return task(slot);
  } finally {
    slot.release();
  }
}

function machineDirectoryIfAny(): string | undefined {
  try {
    return ensureMachineSlotsDirectory();
  } catch {
    return undefined;
  }
}

export function activeSlots(root: string = cacheRoot(), machine: string | undefined = machineDirectoryIfAny()): { index: number; pid: number }[] {
  const cache = resolve(root);
  const own = slotHolders(slotsDirectory(root));
  const shared = machine === undefined || resolve(machine) === resolve(slotsDirectory(root)) ? [] : slotHolders(machine).filter((holder) => holder.cache !== undefined && resolve(holder.cache) === cache);
  return [...own, ...shared].map((holder) => ({ index: holder.index, pid: holder.pid })).sort((a, b) => a.index - b.index || a.pid - b.pid);
}
