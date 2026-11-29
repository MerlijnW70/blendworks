import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { ciPhases, parseCheckArgs, shardPhases, unitPhases } from "../../scripts/lib/ci-check.js";
import { type Durations, scheduledFiles } from "../../scripts/lib/durations.js";
import { BALANCE_RATIO, currentDurations, currentSelection, parseShard, planShard, readSkips, selectForCi, shardLoad, splitShards, withIndirectBlender } from "../../scripts/lib/shard.js";
import { scratch } from "./probes.js";

function synthetic(count: number): { files: string[]; durations: Durations } {
  const files: string[] = [];
  const durations: Durations = {};
  for (let at = 0; at < count; at += 1) {
    const file = `test/file-${String(at).padStart(3, "0")}.test.ts`;
    files.push(file);
    if (at % 7 !== 3) durations[file] = 0.5 + ((at * 37) % 90) + (at % 11 === 0 ? 200 : 0);
  }
  return { files, durations };
}

function balanceBound(files: string[], durations: Durations, count: number): number {
  const total = shardLoad(files, durations, files);
  return Math.max(total / count, ...files.map((file) => shardLoad([file], durations, files)));
}

describe("the shard option", () => {
  it("reads i/N and refuses anything else", () => {
    expect(parseShard("3/10")).toEqual({ index: 3, count: 10 });
    for (const text of ["0/10", "11/10", "3", "a/b", "3/0", "-1/4", ""]) expect(typeof parseShard(text)).toBe("string");
  });

  it("is parsed from the check arguments, and unknown arguments are refused", () => {
    expect(parseCheckArgs(["--shard", "2/4"])).toEqual({ unit: false, shard: { index: 2, count: 4 } });
    expect(parseCheckArgs(["--unit"])).toEqual({ unit: true });
    expect(parseCheckArgs([])).toEqual({ unit: false });
    for (const bad of [["--shard"], ["--shard", "5/4"], ["--shard", "1/2", "--unit"], ["--fast"]]) expect(typeof parseCheckArgs(bad)).toBe("string");
  });
});

describe("the shard split", () => {
  it("covers every file exactly once across the shards, for any N", () => {
    const { files, durations } = synthetic(97);
    for (let count = 1; count <= 40; count += 1) {
      const shards = splitShards(files, durations, count);
      expect(shards).toHaveLength(count);
      expect(shards.flat().sort()).toEqual([...files].sort());
    }
  });

  it("is deterministic whatever the order of the input", () => {
    const { files, durations } = synthetic(60);
    const first = splitShards(files, durations, 9);
    expect(splitShards([...files].reverse(), durations, 9)).toEqual(first);
    expect(splitShards(files, durations, 9)).toEqual(first);
  });

  it("balances the load within the stated ratio of the best possible split", () => {
    const { files, durations } = synthetic(150);
    for (const count of [2, 5, 8, 10, 12]) {
      const loads = splitShards(files, durations, count).map((shard) => shardLoad(shard, durations, files));
      expect(Math.max(...loads)).toBeLessThanOrEqual(balanceBound(files, durations, count) * BALANCE_RATIO);
    }
  });

  it("balances the real test files with the committed durations", () => {
    const selection = currentSelection();
    const files = [...selection.blender, ...selection.bridge];
    const durations = currentDurations();
    for (const count of [8, 10, 12]) {
      const loads = splitShards(files, durations, count).map((shard) => shardLoad(shard, durations, files));
      expect(Math.max(...loads)).toBeLessThanOrEqual(balanceBound(files, durations, count) * BALANCE_RATIO);
    }
  });

  it("assigns a new test file that the durations file does not list", () => {
    const { files, durations } = synthetic(30);
    const added = [...files, "test/brand-new.test.ts"];
    expect(durations["test/brand-new.test.ts"]).toBeUndefined();
    const holders = splitShards(added, durations, 6).filter((shard) => shard.includes("test/brand-new.test.ts"));
    expect(holders).toHaveLength(1);
  });

  it("gives a new file the median time, so it counts as work", () => {
    const durations = { "test/a.test.ts": 100, "test/b.test.ts": 100, "test/c.test.ts": 100 };
    const shards = splitShards(["test/a.test.ts", "test/b.test.ts", "test/c.test.ts", "test/new.test.ts"], durations, 2);
    expect(shards.map((shard) => shard.length).sort()).toEqual([2, 2]);
  });
});

describe("the files each job runs", () => {
  it("run every scheduled test file exactly once between the unit job, the shards and the skip list", () => {
    const selection = currentSelection();
    const durations = currentDurations();
    const count = 10;
    const ran: string[] = [...selection.unit];
    for (let index = 1; index <= count; index += 1) {
      const plan = planShard({ index, count }, selection, durations);
      ran.push(...plan.vitest, ...plan.bridge);
    }
    ran.push(...selection.skipped.map(([file]) => file));
    expect(ran.sort()).toEqual(scheduledFiles());
  });

  it("run only the files of the shard, and leave out the global steps", () => {
    const selection = currentSelection();
    const durations = currentDurations();
    const plan = planShard({ index: 2, count: 10 }, selection, durations);
    const { phases, lines } = shardPhases({ index: 2, count: 10 }, selection, []);
    const text = phases.flat().map((step) => step.args.join(" ")).join("\n");
    expect(text).not.toMatch(/run --silent (rules|typecheck)/);
    for (const file of plan.vitest) expect(text).toContain(file);
    for (const file of plan.bridge) expect(text).toContain(file.split("/").pop() as string);
    const other = planShard({ index: 3, count: 10 }, selection, durations);
    for (const file of other.vitest) expect(text).not.toContain(file);
    expect(lines[0]).toContain("shard 2/10");
  });

  it("leave a plain check unchanged, and run the global steps in the unit job", () => {
    expect(ciPhases({ unit: false }, [])).toBeUndefined();
    const text = unitPhases(currentSelection(), []).flat().map((step) => step.args.join(" ")).join("\n");
    for (const script of ["rules", "typecheck", "build", "test"]) expect(text).toContain(`run --silent ${script}`);
    expect(text).not.toContain("test:bridge");
    expect(text).not.toContain("build:addon");
  });
});

describe("the unit job", () => {
  it("leaves out a test file that reaches Blender through the slot helpers without calling useBlenderSlot", () => {
    const tests = { vitest: ["test/a.test.ts", "test/b.test.ts"], blender: ["test/a.test.ts"], bridge: [] };
    const read = (file: string): string | undefined => (file === "test/b.test.ts" ? 'import { BLENDER_TEST_TIMEOUT_MS } from "./setup/slot.js";' : "plain");
    expect(selectForCi(tests, {}).unit).toEqual(["test/b.test.ts"]);
    const widened = selectForCi(withIndirectBlender(tests, read), {});
    expect(widened.unit).toEqual([]);
    expect(widened.blender).toEqual(["test/a.test.ts", "test/b.test.ts"]);
  });

  it("does not run test/smoke-scenes.test.ts, which renders with Blender", () => {
    expect(currentSelection().unit).not.toContain("test/smoke-scenes.test.ts");
    expect(currentSelection().blender).toContain("test/smoke-scenes.test.ts");
  });
});

describe("the CI skip list", () => {
  it("leaves skipped files out of every job and reports them with their reason", () => {
    const tests = { vitest: ["test/a.test.ts", "test/b.test.ts", "test/c.test.ts"], blender: ["test/b.test.ts", "test/c.test.ts"], bridge: ["bridge/tests/test_x.py", "bridge/tests/test_y.py"] };
    const selection = selectForCi(tests, { "test/c.test.ts": "needs a GPU", "bridge/tests/test_y.py": "host specific", "test/gone.test.ts": "stale" });
    expect(selection.unit).toEqual(["test/a.test.ts"]);
    expect(selection.blender).toEqual(["test/b.test.ts"]);
    expect(selection.bridge).toEqual(["bridge/tests/test_x.py"]);
    expect(selection.skipped).toEqual([["bridge/tests/test_y.py", "host specific"], ["test/c.test.ts", "needs a GPU"]]);
  });

  it("is small, and every entry names a file that exists and gives a reason", () => {
    const skips = readSkips();
    expect(Object.keys(skips).length).toBeLessThanOrEqual(8);
    for (const [file, reason] of Object.entries(skips)) {
      expect(scheduledFiles()).toContain(file);
      expect(reason.length).toBeGreaterThan(15);
    }
  });

  it("refuses an entry without a reason", () => {
    const path = join(scratch("ci-skips"), "skips.json");
    writeFileSync(path, JSON.stringify({ "test/a.test.ts": " " }));
    expect(() => readSkips(path)).toThrow(/needs a reason/);
  });
});
