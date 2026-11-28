import { spawnSync } from "node:child_process";
import { appendFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";
import { descendants, linuxSource, parseWindowsRows, type ProcessTable } from "./memory-meter.js";
import { ensureMachineSlotsDirectory } from "./paths.js";
import { type MemoryOf, queueLines } from "./queue-report.js";
import { GPU_POOL, type Holder, MACHINE_POOL, slotHolders } from "./slot-holders.js";
import { waitingTickets } from "./slot-queue.js";

const WINDOWS_ONCE = "(Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId,PeakWorkingSetSize,WorkingSetSize | ForEach-Object { \"$($_.ProcessId),$($_.ParentProcessId),$($_.PeakWorkingSetSize),$($_.WorkingSetSize)\" }) -join ';'";

export function processTable(): ProcessTable | undefined {
  if (process.platform === "linux") return linuxSource().table();
  if (process.platform !== "win32") return undefined;
  const result = spawnSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", WINDOWS_ONCE], { encoding: "utf8", windowsHide: true, timeout: 30_000 });
  return result.status === 0 ? parseWindowsRows(result.stdout.trim()) : undefined;
}

export function memoryFrom(table: ProcessTable | undefined): MemoryOf | undefined {
  if (table === undefined) return undefined;
  return (holder: Holder) => {
    const root = holder.child?.pid ?? holder.pid;
    const pids = descendants(table, root, true);
    return pids.length === 0 ? undefined : pids.reduce((sum, pid) => sum + (table.get(pid)?.nowMb ?? 0), 0);
  };
}

export type Sample = { at: number; blender: number; gpu: number; waiting: number; holders: string[] };

export function sampleQueue(directory: string, now: number = Date.now()): Sample {
  const blender = slotHolders(directory, MACHINE_POOL);
  const gpu = slotHolders(directory, GPU_POOL);
  const waiting = waitingTickets(directory, MACHINE_POOL).length + waitingTickets(directory, GPU_POOL).length;
  const holders = [...blender.map((holder) => `blender:${holder.pid}:${holder.label ?? ""}`), ...gpu.map((holder) => `gpu:${holder.pid}:${holder.label ?? ""}`)];
  return { at: now, blender: blender.length, gpu: gpu.length, waiting, holders };
}

export async function logQueue(directory: string, log: string, everyMs: number, rounds: number = Number.POSITIVE_INFINITY): Promise<{ blender: number; gpu: number }> {
  const most = { blender: 0, gpu: 0 };
  for (let round = 0; round < rounds; round += 1) {
    const sample = sampleQueue(directory);
    most.blender = Math.max(most.blender, sample.blender);
    most.gpu = Math.max(most.gpu, sample.gpu);
    appendFileSync(log, `${JSON.stringify({ ...sample, most })}\n`);
    if (round + 1 < rounds) await sleep(everyMs);
  }
  return most;
}

function option(args: string[], name: string): string | undefined {
  const at = args.indexOf(name);
  return at >= 0 ? args[at + 1] : undefined;
}

export async function queueMain(args: string[]): Promise<number> {
  const directory = ensureMachineSlotsDirectory();
  const log = option(args, "--log");
  if (log !== undefined) {
    const everyMs = Number(option(args, "--every") ?? "1000");
    const rounds = Number(option(args, "--rounds") ?? "Infinity");
    const most = await logQueue(directory, log, everyMs, rounds);
    console.log(`most Blender slots held at once: ${most.blender}; most GPU slots: ${most.gpu}`);
    return 0;
  }
  for (const line of queueLines(directory, memoryFrom(processTable()))) console.log(line);
  return 0;
}
