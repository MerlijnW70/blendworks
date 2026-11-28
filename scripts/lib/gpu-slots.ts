import { acquireSlot, GPU_POOL, type Slot, type SlotOptions } from "./slots.js";

export const GPU_JOBS_VARIABLE = "BLENDWORKS_GPU_JOBS";
export const DEFAULT_GPU_JOBS = 1;

export function gpuJobs(env: NodeJS.ProcessEnv = process.env, gpus: number = DEFAULT_GPU_JOBS): number {
  const text = env[GPU_JOBS_VARIABLE];
  if (text === undefined || text.trim() === "") return Math.max(1, gpus);
  if (!/^\d+$/.test(text.trim()) || Number(text) < 1) throw new Error(`${GPU_JOBS_VARIABLE} must be a whole number of at least 1, not "${text}"`);
  return Number(text);
}

export function acquireGpuSlot(options: Omit<SlotOptions, "pool"> = {}): Promise<Slot> {
  return acquireSlot({ ...options, pool: GPU_POOL, jobs: options.jobs ?? gpuJobs() });
}
