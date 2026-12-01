import { existsSync, readFileSync } from "node:fs";
import { GROUPS } from "./affected-groups.js";
import { type Selection } from "./affected.js";
import { type Durations } from "./durations.js";
import { type CiSelection, planShard } from "./shard.js";
import { type Scene } from "./smoke-list.js";
import { sceneShard } from "./smoke-shards.js";

export const TEST_SHARDS = 10;
export const SMOKE_SHARDS = 3;

export type CiEvent = { event: string; ref: string; inputFull: boolean; message: string };

export type ModeChoice = { mode: "full" | "affected"; why: string };

export type CiPlan = {
  mode: "full" | "affected";
  why: string;
  base: string | undefined;
  unit: string[];
  blender: string[];
  bridge: string[];
  scenes: string[];
  shards: number[];
  smokeShards: number[];
};

const MAIN = "refs/heads/main";

export function hasFullTrailer(message: string): boolean {
  const paragraphs = message.trim().split(/\r?\n\s*\r?\n/);
  const last = paragraphs[paragraphs.length - 1] ?? "";
  return last.split(/\r?\n/).some((line) => /^full:\s*true\s*$/i.test(line.trim()));
}

export function chooseMode(event: CiEvent): ModeChoice {
  if (event.event === "schedule") return { mode: "full", why: "the nightly run" };
  if (event.ref === MAIN) return { mode: "full", why: event.event === "push" ? "a push to main" : "a run on main" };
  if (event.inputFull) return { mode: "full", why: "the workflow input full: true" };
  if (hasFullTrailer(event.message)) return { mode: "full", why: "the commit trailer Full: true" };
  return { mode: "affected", why: `a ${event.event === "pull_request" ? "pull request" : "branch"} run, so only what the change can break` };
}

export function restrictSelection(all: CiSelection, selection: Selection | undefined): CiSelection {
  if (selection === undefined) return all;
  const vitest = new Set(selection.vitest);
  const bridge = new Set(selection.bridge);
  return { unit: all.unit.filter((file) => vitest.has(file)), blender: all.blender.filter((file) => vitest.has(file)), bridge: all.bridge.filter((file) => bridge.has(file)), skipped: all.skipped };
}

export function busyShards(selection: CiSelection, durations: Durations, count: number = TEST_SHARDS): number[] {
  return Array.from({ length: count }, (_, at) => at + 1).filter((index) => {
    const plan = planShard({ index, count }, selection, durations);
    return plan.vitest.length + plan.bridge.length > 0;
  });
}

export function busySmokeShards(scenes: Scene[], durations: Durations, count: number = SMOKE_SHARDS): number[] {
  return Array.from({ length: count }, (_, at) => at + 1).filter((index) => sceneShard(scenes, durations, { index, count }).length > 0);
}

export type PlanInputs = { choice: ModeChoice; base: string | undefined; all: CiSelection; selection: Selection | undefined; scenes: Scene[]; durations: Durations; smokeDurations: Durations };

export function planCi(inputs: PlanInputs): CiPlan {
  const tests = restrictSelection(inputs.all, inputs.choice.mode === "full" ? undefined : inputs.selection);
  const picked = inputs.choice.mode === "full" || inputs.selection === undefined ? inputs.scenes : inputs.scenes.filter((scene) => inputs.selection?.scenes.includes(scene.name) === true);
  return {
    mode: inputs.choice.mode,
    why: inputs.choice.why,
    base: inputs.base,
    unit: tests.unit,
    blender: tests.blender,
    bridge: tests.bridge,
    scenes: picked.map((scene) => scene.name),
    shards: busyShards(tests, inputs.durations),
    smokeShards: busySmokeShards(picked, inputs.smokeDurations),
  };
}

export function readPlan(path: string): CiPlan {
  if (!existsSync(path)) throw new Error(`no CI plan at ${path}`);
  const plan = JSON.parse(readFileSync(path, "utf8")) as CiPlan;
  for (const key of ["unit", "blender", "bridge", "scenes", "shards", "smokeShards"] as const) if (!Array.isArray(plan[key])) throw new Error(`${path}: the plan has no ${key} list`);
  return plan;
}

export function plannedSelection(all: CiSelection, plan: CiPlan): CiSelection {
  const keep = new Set([...plan.unit, ...plan.blender, ...plan.bridge]);
  return { unit: all.unit.filter((file) => keep.has(file)), blender: all.blender.filter((file) => keep.has(file)), bridge: all.bridge.filter((file) => keep.has(file)), skipped: all.skipped };
}

function list(items: string[], why: (item: string) => string): string[] {
  return items.map((item) => `- \`${item}\`${why(item)}`);
}

export function summaryLines(plan: CiPlan, all: CiSelection, allScenes: Scene[], selection: Selection | undefined): string[] {
  const full = plan.mode === "full" || selection === undefined;
  const why = (item: string): string => {
    if (full) return "";
    const by = selection?.pulledBy.get(item);
    if (by !== undefined) return `: changed ${by.join(", ")}`;
    const group = item.startsWith("bridge/") ? "bridge" : item.startsWith("test/") ? "vitest" : "scenes";
    return selection?.whole[group] !== undefined ? `: ${selection.whole[group]}` : all.unit.includes(item) ? ": a unit test that needs no Blender, always run" : ": always run";
  };
  const lines = [`## Check plan: ${plan.mode}`, "", `Mode: **${plan.mode}**, because ${plan.why}.`, `Base: ${plan.base === undefined ? "none, the whole tree" : `\`${plan.base}\``}`, ""];
  if (!full) {
    lines.push("### Changes", "", ...(selection?.reasons ?? []).map((reason) => `- ${reason}`), "");
    const whole = GROUPS.filter((group) => selection?.whole[group] !== undefined);
    if (whole.length > 0) lines.push(`Whole groups: ${whole.map((group) => `${group} (${selection?.whole[group]})`).join("; ")}`, "");
  }
  const groups: [string, string[], string[]][] = [
    ["unit tests without Blender", plan.unit, all.unit],
    ["vitest files with Blender", plan.blender, all.blender],
    ["bridge test files", plan.bridge, all.bridge],
    ["smoke scenes", plan.scenes, allScenes.map((scene) => scene.name)],
  ];
  lines.push("### Selected", "");
  for (const [name, chosen, universe] of groups) lines.push(`**${name}: ${chosen.length} of ${universe.length}**`, ...list(chosen, why), "");
  lines.push("### Skipped", "");
  for (const [name, chosen, universe] of groups) {
    const skipped = universe.length - chosen.length;
    if (skipped > 0) lines.push(`- ${name}: ${skipped} of ${universe.length} skipped, no change reaches them`);
  }
  const idle = (busy: number[], count: number): string => `${count - busy.length} of ${count} idle${busy.length === count ? "" : ` (busy: ${busy.join(", ") || "none"})`}`;
  lines.push(`- test shards: ${idle(plan.shards, TEST_SHARDS)}`, `- smoke shards: ${idle(plan.smokeShards, SMOKE_SHARDS)}`);
  for (const [file, reason] of all.skipped) lines.push(`- \`${file}\`: skipped on CI (scripts/ci-skips.json): ${reason}`);
  return lines;
}

export function outputLines(plan: CiPlan): string[] {
  return [`plan=${JSON.stringify(plan)}`, `mode=${plan.mode}`, `shards=${JSON.stringify(plan.shards)}`, `smoke=${JSON.stringify(plan.smokeShards)}`];
}
