import { GPU_POOL, type Holder, MACHINE_POOL, type Pool, slotHolders } from "./slot-holders.js";
import { type Ticket, waitingTickets } from "./slot-queue.js";

export const REPORT_EVERY_MS = 60_000;

export type WaitReport = (lines: string[]) => void;

export type MemoryOf = (holder: Holder) => number | undefined;

function clock(ms: number): string {
  return new Date(ms).toISOString().replace("T", " ").replace(/\.\d+Z$/, "");
}

function minutes(ms: number): string {
  return `${(ms / 60_000).toFixed(1)} min`;
}

export function holderLine(holder: Holder, pool: Pool, now: number = Date.now(), memoryOf?: MemoryOf): string {
  const pid = holder.child === undefined ? `pid ${holder.pid}` : `pid ${holder.pid} (Blender ${holder.child.pid})`;
  const memory = memoryOf?.(holder);
  const parts = [`${pool.title} slot ${holder.index}`, pid, `checkout ${holder.checkout ?? "unknown"}`, `label ${holder.label ?? holder.file ?? "unknown"}`, holder.since === undefined ? "since unknown" : `since ${clock(holder.since)} (${minutes(now - holder.since)})`];
  if (memory !== undefined) parts.push(`memory ${Math.round(memory)} MB`);
  return parts.join(", ");
}

function ticketLine(ticket: Ticket, place: number, pool: Pool, now: number): string {
  const parts = [`${place}. ${pool.title}`, `pid ${ticket.pid}`, `checkout ${ticket.checkout ?? "unknown"}`, `label ${ticket.label ?? ticket.file ?? "unknown"}`, `waiting since ${clock(ticket.at)} (${minutes(now - ticket.at)})`];
  if (ticket.held) parts.push("held back by the memory gate");
  return parts.join(", ");
}

export function queueLines(directory: string, memoryOf?: MemoryOf, now: number = Date.now()): string[] {
  const lines = [`Blendworks queue in ${directory}`];
  for (const pool of [MACHINE_POOL, GPU_POOL]) {
    const holders = slotHolders(directory, pool);
    lines.push(`${pool.title} slots held: ${holders.length}`);
    for (const holder of holders) lines.push(`  ${holderLine(holder, pool, now, memoryOf)}`);
  }
  for (const pool of [MACHINE_POOL, GPU_POOL]) {
    const tickets = waitingTickets(directory, pool);
    lines.push(`${pool.title} requests waiting: ${tickets.length}`);
    tickets.forEach((ticket, at) => lines.push(`  ${ticketLine(ticket, at + 1, pool, now)}`));
  }
  return lines;
}

export function waitLines(directory: string, pool: Pool, ticket: string, jobs: number, waitedMs: number, now: number = Date.now()): string[] {
  const tickets = waitingTickets(directory, pool);
  const place = tickets.findIndex((entry) => entry.name === ticket) + 1;
  const holders = slotHolders(directory, pool);
  const position = place > 0 ? `position ${place} of ${tickets.length} in the queue` : "not in the queue";
  return [`waiting ${minutes(waitedMs)} for one of ${jobs} ${pool.title} slots in ${directory}: ${position}, ${holders.length} held`, ...holders.map((holder) => `  ${holderLine(holder, pool, now)}`)];
}

function printToStderr(lines: string[]): void {
  for (const line of lines) process.stderr.write(`${line}\n`);
}

export class WaitReporter {
  private readonly started = performance.now();
  private reported = 0;

  constructor(
    private readonly directory: string,
    private readonly pool: Pool,
    private readonly ticket: string,
    private readonly everyMs: number = REPORT_EVERY_MS,
    private readonly report: WaitReport = printToStderr,
  ) {}

  tick(jobs: number): void {
    const waitedMs = performance.now() - this.started;
    const due = Math.floor(waitedMs / this.everyMs);
    if (due <= this.reported) return;
    this.reported = due;
    this.report(waitLines(this.directory, this.pool, this.ticket, jobs, waitedMs));
  }
}
