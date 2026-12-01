import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { discoverTests, type Tests } from "./affected.js";
import { repoSource } from "./dep-graph.js";
import { BASELINE_DURATIONS, type Durations, readDurations, UNMEASURED_SECONDS } from "./durations.js";
import { repoRoot } from "./paths.js";

export type Shard = { index: number; count: number };

export type Skips = Record<string, string>;

export const CI_SKIPS = join(repoRoot, "scripts", "ci-skips.json");

export const BALANCE_RATIO = 4 / 3;

export function parseShard(text: string): Shard | string {
  const match = /^(\d+)\/(\d+)$/.exec(text.trim());
  const usage = `--shard needs i/N with 1 <= i <= N, such as 3/10, not "${text}"`;
  if (match === null) return usage;
  const index = Number(match[1]);
  const count = Number(match[2]);
  return index >= 1 && index <= count ? { index, count } : usage;
}

export function fallbackSeconds(files: string[], durations: Durations): number {
  const known = files.flatMap((file) => (durations[file] === undefined ? [] : [durations[file] as number])).sort((a, b) => a - b);
  return known.length === 0 ? UNMEASURED_SECONDS : (known[Math.floor(known.length / 2)] as number);
}

export function splitShards(files: string[], durations: Durations, count: number): string[][] {
  const fallback = fallbackSeconds(files, durations);
  const seconds = (file: string): number => durations[file] ?? fallback;
  const shards: string[][] = Array.from({ length: count }, () => []);
  const loads = new Array<number>(count).fill(0);
  const order = [...new Set(files)].sort((a, b) => seconds(b) - seconds(a) || a.localeCompare(b));
  for (const file of order) {
    let lightest = 0;
    for (let at = 1; at < count; at += 1) if ((loads[at] as number) < (loads[lightest] as number)) lightest = at;
    (shards[lightest] as string[]).push(file);
    loads[lightest] = (loads[lightest] as number) + seconds(file);
  }
  return shards.map((shard) => shard.sort());
}

export function shardLoad(files: string[], durations: Durations, universe: string[] = files): number {
  const fallback = fallbackSeconds(universe, durations);
  return files.reduce((sum, file) => sum + (durations[file] ?? fallback), 0);
}

export function readSkips(path: string = CI_SKIPS): Skips {
  if (!existsSync(path)) return {};
  const parsed = JSON.parse(readFileSync(path, "utf8")) as unknown;
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error(`${path} must map a test file to the reason it is skipped`);
  for (const [file, reason] of Object.entries(parsed)) if (typeof reason !== "string" || reason.trim() === "") throw new Error(`${path}: ${file} needs a reason`);
  return parsed as Skips;
}

export type CiSelection = { unit: string[]; blender: string[]; bridge: string[]; skipped: [string, string][] };

export function selectForCi(tests: Tests, skips: Skips): CiSelection {
  const heavy = new Set(tests.blender);
  const kept = (file: string): boolean => skips[file] === undefined;
  const everything = new Set([...tests.vitest, ...tests.bridge]);
  const skipped = Object.entries(skips).filter(([file]) => everything.has(file)).sort(([a], [b]) => a.localeCompare(b));
  return { unit: tests.vitest.filter((file) => !heavy.has(file) && kept(file)), blender: tests.blender.filter(kept), bridge: tests.bridge.filter(kept), skipped };
}

export type ShardPlan = { vitest: string[]; bridge: string[]; seconds: number };

export function planShard(shard: Shard, selection: CiSelection, durations: Durations): ShardPlan {
  const files = [...selection.blender, ...selection.bridge];
  const mine = new Set(splitShards(files, durations, shard.count)[shard.index - 1]);
  return { vitest: selection.blender.filter((file) => mine.has(file)), bridge: selection.bridge.filter((file) => mine.has(file)), seconds: shardLoad([...mine], durations, files) };
}

export const SLOT_IMPORT = "setup/slot.js";
const SLOT_IMPORT_LINE = /^\s*import\b[^;\n]*["'][^"'\n]*setup\/slot\.js["']/m;

export function withIndirectBlender(tests: Tests, read: (file: string) => string | undefined): Tests {
  const heavy = new Set(tests.blender);
  const indirect = tests.vitest.filter((file) => !heavy.has(file) && SLOT_IMPORT_LINE.test(read(file) ?? ""));
  return { ...tests, blender: [...tests.blender, ...indirect].sort() };
}

export function currentSelection(skips: Skips = readSkips()): CiSelection {
  const source = repoSource();
  return selectForCi(withIndirectBlender(discoverTests(source), source.read), skips);
}

export function currentDurations(): Durations {
  return readDurations(BASELINE_DURATIONS);
}

export function skipLines(selection: CiSelection): string[] {
  if (selection.skipped.length === 0) return ["no test files are skipped on CI"];
  return [`${selection.skipped.length} test files are skipped on CI (scripts/ci-skips.json):`, ...selection.skipped.map(([file, reason]) => `  ${file}: ${reason}`)];
}
