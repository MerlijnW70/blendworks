import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { holderAlive, readOwner } from "./locks.js";

export type Pool = { prefix: string; queue: string; title: string };

export const MACHINE_POOL: Pool = { prefix: "slot", queue: "queue", title: "Blender" };
export const GPU_POOL: Pool = { prefix: "gpu", queue: "gpu-queue", title: "GPU" };

export type Child = { pid: number; file: string | undefined; shared: boolean };

export type Holder = {
  index: number;
  pid: number;
  since?: number | undefined;
  file: string | undefined;
  needMb: number | undefined;
  stage?: string | undefined;
  checkout?: string | undefined;
  cache?: string | undefined;
  label?: string | undefined;
  child: Child | undefined;
};

export function lockPath(directory: string, index: number, pool: Pool = MACHINE_POOL): string {
  return join(directory, `${pool.prefix}-${index}.lock`);
}

export function childPath(directory: string, index: number, pool: Pool = MACHINE_POOL): string {
  return join(directory, `${pool.prefix}-${index}.child`);
}

export function readChild(path: string): (Child & { token: string }) | undefined {
  try {
    const parsed = JSON.parse(readFileSync(path, "utf8")) as { pid?: unknown; file?: unknown; token?: unknown; shared?: unknown };
    if (typeof parsed.pid !== "number" || typeof parsed.token !== "string") return undefined;
    return { pid: parsed.pid, file: typeof parsed.file === "string" ? parsed.file : undefined, token: parsed.token, shared: parsed.shared === true };
  } catch {
    return undefined;
  }
}

function lockPattern(pool: Pool): RegExp {
  return new RegExp(`^${pool.prefix}-(\\d+)\\.lock$`);
}

export function slotHolders(directory: string, pool: Pool = MACHINE_POOL): Holder[] {
  let names: string[];
  try {
    names = readdirSync(directory);
  } catch {
    return [];
  }
  const pattern = lockPattern(pool);
  const out: Holder[] = [];
  for (const name of names) {
    const match = pattern.exec(name);
    if (match === null) continue;
    const path = join(directory, name);
    const owner = readOwner(path);
    if (owner === undefined || owner === "unreadable" || !holderAlive(path)) continue;
    const index = Number(match[1]);
    const child = readChild(childPath(directory, index, pool));
    out.push({
      index,
      pid: owner.pid,
      since: owner.since,
      file: owner.file,
      needMb: owner.needMb,
      stage: owner.stage,
      checkout: owner.checkout,
      cache: owner.cache,
      label: owner.label,
      child: child !== undefined && child.token === owner.token ? { pid: child.pid, file: child.file, shared: child.shared } : undefined,
    });
  }
  return out.sort((a, b) => a.index - b.index);
}

export function busySlots(directory: string, jobs: number, pool: Pool = MACHINE_POOL): number {
  let busy = 0;
  for (let index = 0; index < jobs; index += 1) {
    if (holderAlive(lockPath(directory, index, pool))) busy += 1;
  }
  return busy;
}
