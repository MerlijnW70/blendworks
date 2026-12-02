import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { groupedStudy, planted } from "../../scripts/lib/mutation-groups.js";
import { MUTANT_MESSAGE, mutate } from "../../scripts/lib/mutation.js";
import { type Suite, withMutants } from "../../scripts/lib/mutation-study.js";
import { chunks, rankTests } from "../../scripts/lib/mutation-witness.js";
import { scratch } from "./probes.js";

const MODULES: Record<string, string> = {
  "src/one.ts": "export function one(): number {\n  return 1;\n}\n",
  "src/two.ts": "export function two(): number {\n  return 2;\n}\n",
  "src/three.ts": "export function three(): number {\n  return 3;\n}\n",
};
const TESTS = ["test/a.test.ts", "test/b.test.ts"];

function tree(): { root: string; cache: string } {
  const root = scratch("mutation-guard");
  for (const [file, text] of Object.entries({ ...MODULES, ...Object.fromEntries(TESTS.map((file) => [file, "export {};\n"])) })) {
    mkdirSync(join(root, file, ".."), { recursive: true });
    writeFileSync(join(root, file), text);
  }
  execFileSync("git", ["init", "--quiet"], { cwd: root });
  return { root, cache: join(root, ".cache") };
}

function broken(root: string): string[] {
  return Object.keys(MODULES).filter((file) => readFileSync(join(root, file), "utf8").includes(MUTANT_MESSAGE));
}

describe("the mutation study's hold on the tree", () => {
  it("refuses to plant mutants while another run's recovery record is in place, and leaves the files alone", async () => {
    const { root, cache } = tree();
    mkdirSync(cache, { recursive: true });
    writeFileSync(join(cache, "mutation-recovery.json"), "[]");
    const mutant = mutate("src/one.ts", MODULES["src/one.ts"] as string);
    await expect(withMutants(root, [mutant], async () => 1, cache)).rejects.toThrow(/another mutation run holds this tree/);
    expect(broken(root)).toEqual([]);
  });

  it("blames no mutant for a test that failed with the whole group once and passes when the group is planted again", async () => {
    const { root, cache } = tree();
    let groupRuns = 0;
    const suite: Suite = async (folder, only) => {
      const planted = broken(folder);
      const files = only ?? TESTS;
      const failing = files.filter((file) => {
        if (file === "test/a.test.ts") return planted.includes("src/one.ts");
        if (planted.length < 3) return false;
        groupRuns += 1;
        return groupRuns <= 2;
      });
      return { failing, files: files.length, fixtureBuildFailed: false, seconds: 0 };
    };
    const study = await groupedStudy(root, Object.keys(MODULES), suite, { cache, log: () => undefined, select: (_, file) => ({ selected: new Set(file === "src/one.ts" ? ["test/a.test.ts"] : []), everything: false }) });
    expect(study.results.map((result) => result.missed)).toEqual([[], [], []]);
    expect(broken(root)).toEqual([]);
  });

  it("breaks a module whose selection is the whole suite alone and names the test that catches it, or reports that it survives", async () => {
    const { root, cache } = tree();
    writeFileSync(join(root, "test/a.test.ts"), 'import { one } from "../src/one.js";\nexport {};\n');
    const suite: Suite = async (folder, only) => {
      const planted = broken(folder);
      const files = only ?? TESTS;
      return { failing: files.filter((file) => file === "test/a.test.ts" && planted.includes("src/one.ts")), files: files.length, fixtureBuildFailed: false, seconds: 0 };
    };
    const study = await groupedStudy(root, ["src/one.ts", "src/two.ts"], suite, { cache, log: () => undefined, select: () => ({ selected: new Set(), everything: true }) });
    expect(study.results.map((result) => [result.module, result.everything, result.failing])).toEqual([
      ["src/one.ts", true, ["test/a.test.ts"]],
      ["src/two.ts", true, []],
    ]);
    expect(broken(root)).toEqual([]);
  });

  it("tries the tests that name a module first, in chunks that double", () => {
    const texts: Record<string, string> = { "test/x.test.ts": "nothing", "test/y.test.ts": "uses select_faces and selection", "test/z.test.ts": "selection" };
    expect(rankTests(Object.keys(texts), ["selection", "select_faces"], (file) => texts[file])).toEqual(["test/y.test.ts", "test/z.test.ts", "test/x.test.ts"]);
    expect(chunks(Array.from({ length: 13 }, (_, at) => String(at))).map((chunk) => chunk.length)).toEqual([4, 8, 1]);
  });
});

describe("planting several function mutants of one module", () => {
  it("plants one mutant per file that breaks every named function of it", () => {
    const original = "def first():\n    return 1\n\n\ndef second():\n    return 2\n\n\ndef third():\n    return 3\n";
    const entry = (name: string) => ({ mutant: mutate("bridge/a.py", original, new Set([name])), original, only: new Set([name]) });
    const mutants = planted([entry("first"), entry("third")]);
    expect(mutants.map((mutant) => [mutant.file, mutant.functions])).toEqual([["bridge/a.py", 2]]);
  });
});
