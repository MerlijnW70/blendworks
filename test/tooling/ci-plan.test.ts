import { readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { type Selection } from "../../scripts/lib/affected.js";
import { parseCheckArgs } from "../../scripts/lib/ci-check.js";
import { busyShards, chooseMode, type CiPlan, hasFullTrailer, type ModeChoice, outputLines, planCi, plannedSelection, readPlan, SMOKE_SHARDS, summaryLines, TEST_SHARDS } from "../../scripts/lib/ci-plan.js";
import { parseYaml, type Yaml } from "../../scripts/lib/mini-yaml.js";
import { type CiSelection } from "../../scripts/lib/shard.js";
import { SCENES } from "../../scripts/lib/smoke-list.js";
import { scratch } from "./probes.js";

const REPO = resolve(import.meta.dirname, "../..");
const WORKFLOW = readFileSync(join(REPO, ".github", "workflows", "check.yml"), "utf8");

type Step = { env?: Record<string, string>; uses?: string; run?: string; if?: string; name?: string };

function object(value: Yaml | undefined): Record<string, Yaml> {
  return value !== undefined && typeof value === "object" && !Array.isArray(value) ? value : {};
}

const jobs = object(object(parseYaml(WORKFLOW))["jobs"]);

function job(name: string): Record<string, Yaml> {
  return object(jobs[name]);
}

function steps(name: string): Step[] {
  const list = job(name)["steps"];
  return (Array.isArray(list) ? list : []).map((step) => step as unknown as Step);
}

function matrix(name: string): number[] {
  return JSON.parse(String(object(object(job(name)["strategy"])["matrix"])["shard"])) as number[];
}

const ALL: CiSelection = {
  unit: ["test/clock.test.ts", "test/words.test.ts"],
  blender: ["test/a.test.ts", "test/b.test.ts", "test/c.test.ts"],
  bridge: ["bridge/tests/test_rocks.py", "bridge/tests/test_sky.py", "bridge/tests/test_trees.py"],
  skipped: [["test/live.test.ts", "needs the network"]],
};

function selection(overrides: Partial<Selection> = {}): Selection {
  return {
    vitest: ["test/clock.test.ts", "test/words.test.ts", "test/b.test.ts"],
    bridge: ["bridge/tests/test_rocks.py"],
    scenes: ["engine-studio"],
    everything: false,
    whole: {},
    fixtures: false,
    reasons: ["bridge/blendworks_bridge/packs/rocks/fracturing.py: what calls it -> 2 tests"],
    byChange: new Map(),
    pulledBy: new Map([
      ["bridge/tests/test_rocks.py", ["bridge/blendworks_bridge/packs/rocks/fracturing.py"]],
      ["test/b.test.ts", ["bridge/blendworks_bridge/packs/rocks/fracturing.py"]],
      ["engine-studio", ["bridge/blendworks_bridge/packs/rocks/fracturing.py"]],
    ]),
    ...overrides,
  };
}

const AFFECTED = { mode: "affected" as const, why: "a branch run" };

function plan(choice: ModeChoice = AFFECTED, picked: Selection | undefined = selection()): CiPlan {
  return planCi({ choice, base: "abc123", all: ALL, selection: picked, scenes: SCENES, durations: {}, smokeDurations: {} });
}

describe("the mode of a CI run", () => {
  it("is full on main, nightly, by the workflow input or by the commit trailer, and affected on a branch", () => {
    const branch = { event: "push", ref: "refs/heads/rocks", inputFull: false, message: "Rocks\n" };
    expect(chooseMode(branch).mode).toBe("affected");
    expect(chooseMode({ ...branch, event: "workflow_dispatch" }).mode).toBe("affected");
    expect(chooseMode({ ...branch, event: "pull_request", ref: "refs/pull/4/merge" }).mode).toBe("affected");
    expect(chooseMode({ ...branch, ref: "refs/heads/main" })).toEqual({ mode: "full", why: "a push to main" });
    expect(chooseMode({ ...branch, event: "schedule", ref: "refs/heads/main" }).why).toBe("the nightly run");
    expect(chooseMode({ ...branch, event: "workflow_dispatch", inputFull: true }).why).toBe("the workflow input full: true");
    expect(chooseMode({ ...branch, message: "Rocks\n\nFull: true\n" }).why).toBe("the commit trailer Full: true");
  });

  it("reads the full trailer only from the last paragraph of the message", () => {
    expect(hasFullTrailer("Title\n\nfull: true")).toBe(true);
    expect(hasFullTrailer("Title\n\nSigned-off-by: a\nFull: TRUE\n")).toBe(true);
    expect(hasFullTrailer("Full: true\n\nTitle body")).toBe(false);
    expect(hasFullTrailer("Title\n\nFull: false")).toBe(false);
  });
});

describe("the CI plan", () => {
  it("keeps every test and scene in a full run", () => {
    const full = plan({ mode: "full", why: "a push to main" }, undefined);
    expect([full.unit, full.blender, full.bridge]).toEqual([ALL.unit, ALL.blender, ALL.bridge]);
    expect(full.scenes).toEqual(SCENES.map((scene) => scene.name));
    expect(full.shards).toEqual([1, 2, 3, 4, 5, 6]);
    expect(full.smokeShards).toEqual([1, 2, 3]);
  });

  it("keeps only the selected files and scenes in an affected run, and leaves the other shards idle", () => {
    const affected = plan();
    expect(affected.blender).toEqual(["test/b.test.ts"]);
    expect(affected.bridge).toEqual(["bridge/tests/test_rocks.py"]);
    expect(affected.scenes).toEqual(["engine-studio"]);
    expect(affected.shards).toHaveLength(2);
    expect(affected.smokeShards).toHaveLength(1);
    expect(busyShards({ ...ALL, blender: [], bridge: [] }, {})).toEqual([]);
  });

  it("gives a shard exactly the files the start job planned", () => {
    const affected = plan();
    expect(plannedSelection(ALL, affected)).toEqual({ unit: ALL.unit, blender: ["test/b.test.ts"], bridge: ["bridge/tests/test_rocks.py"], skipped: ALL.skipped });
    const path = join(scratch("ci-plan"), "plan.json");
    writeFileSync(path, JSON.stringify(affected));
    expect(readPlan(path)).toEqual(affected);
    writeFileSync(path, JSON.stringify({ mode: "full" }));
    expect(() => readPlan(path)).toThrow(/no unit list/);
  });

  it("prints the mode, the base, every selected file with why it was pulled in, and every skipped group", () => {
    const text = summaryLines(plan(), ALL, SCENES, selection()).join("\n");
    expect(text).toContain("Mode: **affected**, because a branch run.");
    expect(text).toContain("Base: `abc123`");
    expect(text).toContain("- `bridge/tests/test_rocks.py`: changed bridge/blendworks_bridge/packs/rocks/fracturing.py");
    expect(text).toContain("- `engine-studio`: changed bridge/blendworks_bridge/packs/rocks/fracturing.py");
    expect(text).toContain("- `test/clock.test.ts`: a unit test that needs no Blender, always run");
    expect(text).toContain("vitest files with Blender: 2 of 3 skipped, no change reaches them");
    expect(text).toContain(`smoke scenes: ${SCENES.length - 1} of ${SCENES.length} skipped`);
    expect(text).toContain("test/live.test.ts`: skipped on CI (scripts/ci-skips.json): needs the network");
    const whole = summaryLines(plan(), ALL, SCENES, selection({ whole: { bridge: "bridge/tests/harness.py: a bridge test helper" }, pulledBy: new Map() })).join("\n");
    expect(whole).toContain("- `bridge/tests/test_rocks.py`: bridge/tests/harness.py: a bridge test helper");
  });

  it("passes the plan, the mode and the busy shards as job outputs", () => {
    const affected = plan();
    const lines = outputLines(affected);
    expect(JSON.parse((lines[0] as string).slice("plan=".length))).toEqual(affected);
    expect(lines.slice(1)).toEqual(["mode=affected", `shards=${JSON.stringify(affected.shards)}`, `smoke=${JSON.stringify(affected.smokeShards)}`]);
    expect(lines.every((line) => !line.includes("\n"))).toBe(true);
  });

  it("is read by check and refused without a shard or the unit job", () => {
    expect(parseCheckArgs(["--shard", "2/10", "--plan", "p.json"])).toEqual({ unit: false, shard: { index: 2, count: 10 }, plan: "p.json" });
    expect(parseCheckArgs(["--plan", "p.json"])).toBe("--plan needs --shard or --unit");
  });
});

describe("the check workflow with a plan", () => {
  it("computes the plan once in the start job, with the whole history for the merge base", () => {
    const outputs = object(job("start")["outputs"]);
    expect(Object.keys(outputs).sort()).toEqual(["mode", "plan", "scope", "shards", "smoke", "time"]);
    const start = steps("start");
    expect(start.some((step) => step.run?.startsWith("npm run ci:plan") === true)).toBe(true);
    expect(WORKFLOW).toContain("fetch-depth: 0");
    expect(start.find((step) => step.run?.startsWith("npm run ci:plan") === true)?.env?.["FULL_INPUT"]).toBe("${{ inputs.full }}");
    expect(start.find((step) => step.run?.startsWith("npm run ci:plan") === true)?.env?.["BASE_REF"]).toBe("origin/${{ inputs.base || 'main' }}");
    expect(JSON.parse(readFileSync(join(REPO, "package.json"), "utf8")).scripts["ci:plan"]).toBe("tsx scripts/ci-plan.mjs");
  });

  it("runs the shards the plan sizes, each skipping every step when the plan gives it nothing", () => {
    for (const [name, count, output] of [["shard", TEST_SHARDS, "shards"], ["smoke", SMOKE_SHARDS, "smoke"]] as const) {
      expect(matrix(name)).toEqual(Array.from({ length: count }, (_, at) => at + 1));
      expect(job(name)["needs"]).toBe("start");
      expect(object(job(name)["env"])["WORK"]).toBe(`\${{ contains(fromJSON(needs.start.outputs.${output}), matrix.shard) }}`);
      const [idle, ...rest] = steps(name);
      expect(idle?.if).toBe("env.WORK != 'true'");
      for (const step of rest) expect(step.if ?? "", step.name ?? step.uses ?? step.run).toMatch(/env\.WORK == 'true'$/);
      const write = rest.findIndex((step) => step.env?.["PLAN"] !== undefined);
      expect(rest[write]?.env?.["PLAN"]).toBe("${{ needs.start.outputs.plan }}");
      expect(rest[write]?.run).toBe(`printf '%s' "$PLAN" > "$RUNNER_TEMP/ci-plan.json"`);
      const run = rest.findIndex((step) => step.run?.includes('--plan "$RUNNER_TEMP/ci-plan.json"') === true);
      expect(run).toBeGreaterThan(write);
      expect(rest.filter((step) => step.env?.["PLAN"] !== undefined)).toHaveLength(1);
    }
    expect(job("unit")["needs"]).toBe("start");
  });

  it("offers the full input by hand and a nightly full run", () => {
    const on = object(object(parseYaml(WORKFLOW))["on"]);
    expect(object(object(object(on["workflow_dispatch"])["inputs"])["full"])["type"]).toBe("boolean");
    expect(WORKFLOW).toMatch(/schedule:\n\s+- cron: "[\d *]+"/);
  });
});
