export const HELD_VARIABLE = "BLENDWORKS_SLOT_HELD";

const covering: string[] = [];
let inherited: string | undefined;

export function coverChildren(lock: string): void {
  if (covering.length === 0) inherited = process.env[HELD_VARIABLE];
  covering.push(lock);
  process.env[HELD_VARIABLE] = lock;
}

export function uncoverChildren(lock: string): void {
  const at = covering.lastIndexOf(lock);
  if (at < 0) return;
  covering.splice(at, 1);
  const latest = covering.at(-1);
  if (latest !== undefined) process.env[HELD_VARIABLE] = latest;
  else if (inherited === undefined) delete process.env[HELD_VARIABLE];
  else process.env[HELD_VARIABLE] = inherited;
}

export function coveredLocks(): string[] {
  return [...covering];
}
