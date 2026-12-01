import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { groupedStudy } from "../../scripts/lib/mutation-groups.js";
import { MUTANT_MESSAGE, mutate } from "../../scripts/lib/mutation.js";
import { type Suite, withMutants } from "../../scripts/lib/mutation-study.js";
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
});
