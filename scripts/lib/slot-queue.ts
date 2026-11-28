import { randomUUID } from "node:crypto";
import { mkdirSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { trackHeartbeat, untrackHeartbeat } from "./heartbeat.js";
import { fresh, processAlive } from "./locks.js";
import { MACHINE_POOL, type Pool } from "./slot-holders.js";

export const TICKET = /^(\d{15})-(\d{6})-(\d+)-[0-9a-f]{8}\.ticket$/;
export const HELD = "held by the memory gate";

export type TicketInfo = { label?: string; checkout?: string; file?: string };

export type Ticket = TicketInfo & { name: string; pid: number; at: number; held: boolean };

let ticketSequence = 0;

export function queueDirectory(directory: string, pool: Pool = MACHINE_POOL): string {
  return join(directory, pool.queue);
}

export function removeQuietly(path: string): void {
  try {
    unlinkSync(path);
  } catch {
    return;
  }
}

function ticketText(info: TicketInfo, held: boolean): string {
  return JSON.stringify({ ...info, held });
}

export function joinQueue(directory: string, pool: Pool, info: TicketInfo): string {
  const queue = queueDirectory(directory, pool);
  mkdirSync(queue, { recursive: true });
  ticketSequence = (ticketSequence + 1) % 1_000_000;
  const ticket = `${String(Date.now()).padStart(15, "0")}-${String(ticketSequence).padStart(6, "0")}-${process.pid}-${randomUUID().slice(0, 8)}.ticket`;
  writeFileSync(join(queue, ticket), ticketText(info, false), { flag: "wx" });
  trackHeartbeat(join(queue, ticket));
  return ticket;
}

export function leaveQueue(directory: string, pool: Pool, ticket: string): void {
  const path = join(queueDirectory(directory, pool), ticket);
  untrackHeartbeat(path);
  removeQuietly(path);
}

export function markHeld(directory: string, pool: Pool, ticket: string, info: TicketInfo): boolean {
  try {
    writeFileSync(join(queueDirectory(directory, pool), ticket), ticketText(info, true));
    return true;
  } catch {
    return false;
  }
}

function readTicket(path: string): { info: TicketInfo; held: boolean } {
  let text: string;
  try {
    text = readFileSync(path, "utf8");
  } catch {
    return { info: {}, held: false };
  }
  if (text === HELD) return { info: {}, held: true };
  try {
    const parsed = JSON.parse(text) as Record<string, unknown>;
    const info: TicketInfo = {};
    for (const field of ["label", "checkout", "file"] as const) if (typeof parsed[field] === "string") info[field] = parsed[field];
    return { info, held: parsed.held === true };
  } catch {
    return { info: {}, held: false };
  }
}

export function waitingTickets(directory: string, pool: Pool = MACHINE_POOL): Ticket[] {
  const queue = queueDirectory(directory, pool);
  let names: string[];
  try {
    names = readdirSync(queue);
  } catch {
    return [];
  }
  const out: Ticket[] = [];
  for (const name of names.sort()) {
    const match = TICKET.exec(name);
    if (match === null) continue;
    const pid = Number(match[3]);
    const path = join(queue, name);
    if (!processAlive(pid) || !fresh(path)) {
      removeQuietly(path);
      continue;
    }
    const { info, held } = readTicket(path);
    out.push({ ...info, name, pid, at: Number(match[1]), held });
  }
  return out;
}

export function ticketsAhead(directory: string, pool: Pool, ticket: string, skipPid?: number): { ahead: number; heldAhead: boolean } {
  let ahead = 0;
  let heldAhead = false;
  for (const entry of waitingTickets(directory, pool)) {
    if (entry.name >= ticket) break;
    if (skipPid !== undefined && entry.pid === skipPid) continue;
    ahead += 1;
    heldAhead ||= entry.held;
  }
  return { ahead, heldAhead };
}
