import { plannedSelection, readPlan } from "./ci-plan.js";
import { npmStep, type Step } from "./pipeline.js";
import { type CiSelection, currentDurations, currentSelection, parseShard, planShard, type Shard, skipLines } from "./shard.js";

export type CheckArgs = { shard?: Shard; unit: boolean; plan?: string };

export function parseCheckArgs(argv: string[]): CheckArgs | string {
  const out: CheckArgs = { unit: false };
  for (let at = 0; at < argv.length; at += 1) {
    const argument = argv[at] as string;
    if (argument === "--shard") {
      const parsed = parseShard(argv[at + 1] ?? "");
      if (typeof parsed === "string") return parsed;
      out.shard = parsed;
      at += 1;
    } else if (argument === "--unit") out.unit = true;
    else if (argument === "--plan" && argv[at + 1] !== undefined) {
      out.plan = argv[at + 1] as string;
      at += 1;
    } else return `unknown argument ${argument}; usage: npm run check -- [--shard i/N | --unit] [--plan <ci plan file>]`;
  }
  if (out.shard !== undefined && out.unit) return "--shard and --unit cannot be combined";
  if (out.plan !== undefined && out.shard === undefined && !out.unit) return "--plan needs --shard or --unit";
  return out;
}

const NEEDS_FIXTURES = /^test\/judge\//;

export function unitPhases(selection: CiSelection, reporters: string[]): Step[][] {
  const steps = [npmStep("rules"), npmStep("typecheck"), npmStep("build")];
  if (selection.unit.length > 0) steps.push(npmStep("test", selection.unit, { BLENDWORKS_FIXTURES: "skip" }, reporters));
  return [steps];
}

export function shardPhases(shard: Shard, selection: CiSelection, reporters: string[]): { phases: Step[][]; lines: string[] } {
  const plan = planShard(shard, selection, currentDurations());
  const fixtures = plan.vitest.some((file) => NEEDS_FIXTURES.test(file));
  const steps: Step[] = [npmStep("build"), npmStep("build:addon")];
  if (plan.vitest.length > 0) steps.push(npmStep("test", plan.vitest, fixtures ? {} : { BLENDWORKS_FIXTURES: "skip" }, reporters));
  if (plan.bridge.length > 0) steps.push(npmStep("test:bridge", plan.bridge.map((file) => file.split("/").pop() as string)));
  const lines = [`shard ${shard.index}/${shard.count}: ${plan.vitest.length} vitest files and ${plan.bridge.length} bridge test files, about ${plan.seconds.toFixed(0)} s of work`, ...skipLines(selection)];
  return { phases: [steps], lines };
}

export function ciPhases(args: CheckArgs, reporters: string[]): { phases: Step[][]; lines: string[] } | undefined {
  if (args.shard === undefined && !args.unit) return undefined;
  const selection = args.plan === undefined ? currentSelection() : plannedSelection(currentSelection(), readPlan(args.plan));
  if (args.shard !== undefined) return shardPhases(args.shard, selection, reporters);
  return { phases: unitPhases(selection, reporters), lines: [`unit job: ${selection.unit.length} vitest files that need no Blender`, ...skipLines(selection)] };
}
