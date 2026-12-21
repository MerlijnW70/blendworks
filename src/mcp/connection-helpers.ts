import { type BridgeArgs, BridgeError, type BridgeLink } from "./protocol.js";

export const PROGRESS_INTERVAL_MS = 10_000;
export const CLOSE_LIMIT_MS = 6_000;
export const RESTART_DELAYS_MS = [500, 2_000];

export interface ConnectionOptions {
  open: () => Promise<BridgeLink>;
  owned: boolean;
  label: string;
  timeoutFor?: (cmd: string) => number;
  progressIntervalMs?: number;
  closeLimitMs?: number;
  restartDelaysMs?: number[];
  deadAfterFailures?: number;
  failureWindowMs?: number;
  deadCooldownMs?: number;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
}

export interface Progress {
  state: "queued" | "running";
  cmd: string;
  elapsedMs: number;
  timeoutMs: number;
  ahead: number;
}

export interface RequestOptions {
  timeoutMs?: number;
  signal?: AbortSignal;
  onProgress?: (progress: Progress) => void;
}

export interface CallOutcome {
  result: Record<string, unknown>;
  notices: string[];
}

export class Interrupt extends Error {}
export class Timeout extends Interrupt {}
export class Cancelled extends Interrupt {}
export class Closed extends Interrupt {}

export interface Job {
  cmd: string;
  args: BridgeArgs;
  options: RequestOptions;
  timeoutMs: number;
  queuedAt: number;
  startedAt: number | undefined;
  resolve: (outcome: CallOutcome) => void;
  reject: (error: unknown) => void;
  interrupt: (reason: Interrupt) => void;
  cleanup: () => void;
}

export function message(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export function withNotices(error: unknown, notices: string[]): unknown {
  if (notices.length === 0 || !(error instanceof BridgeError)) return error;
  return new BridgeError(error.code, `${notices.join(" ")} ${error.message}`, error.detail);
}

export function seconds(ms: number): string {
  return `${Math.round(ms / 100) / 10} s`;
}

export function within<T>(work: Promise<T>, limitMs: number): Promise<T | undefined> {
  let timer: NodeJS.Timeout | undefined;
  const late = new Promise<undefined>((resolve) => {
    timer = setTimeout(() => resolve(undefined), limitMs);
  });
  return Promise.race([work, late]).finally(() => clearTimeout(timer));
}

export function callWithin(link: BridgeLink, job: Job): Promise<Record<string, unknown>> {
  let timer: NodeJS.Timeout | undefined;
  const stopped = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Timeout()), job.timeoutMs);
    job.interrupt = (reason) => reject(reason);
  });
  return Promise.race([link.call(job.cmd, job.args), stopped]).finally(() => {
    clearTimeout(timer);
    job.interrupt = () => undefined;
  });
}
