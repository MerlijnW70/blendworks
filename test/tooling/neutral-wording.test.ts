import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { SYSTEM_PROMPT, trustedBlock } from "../../src/judge/visual/prompt.js";
import { freshDir } from "../judge/helpers.js";

const REPO = resolve(import.meta.dirname, "../..");
const TRACE = new RegExp(["hir" + "er", "paid" + " work", "paid" + " job", "job [A-Z]\b", "P[0-9]+ job", "plan" + " item", "job" + " spec", "job's" + " spec", "owned by the [a-z]+" + " job"].join("|"), "i");

function tracked(): string[] {
  return execFileSync("git", ["ls-files", "-z"], { cwd: REPO, encoding: "utf8" }).split("\0").filter((name) => name !== "" && existsSync(join(REPO, name)) && /\.(ts|py|mjs|md|json)$/.test(name));
}

function runRules(text: string) {
  const folder = freshDir("neutral-wording", "rules");
  mkdirSync(join(folder, "src"), { recursive: true });
  writeFileSync(join(folder, "package.json"), JSON.stringify({ dependencies: {}, devDependencies: {} }));
  writeFileSync(join(folder, "notes.md"), text);
  execFileSync("git", ["init", "-q"], { cwd: folder });
  execFileSync("git", ["add", "-A"], { cwd: folder });
  const ran = spawnSync(process.execPath, [join(REPO, "scripts/rules.mjs")], { cwd: folder, encoding: "utf8" });
  return { code: ran.status, output: `${ran.stdout}${ran.stderr}` };
}

describe("the repository carries no wording from how it was built", () => {
  it("has a visual judge prompt about a user and a brief, with no hiring or payment", () => {
    const block = trustedBlock("a red crate", [{ id: "matches-brief", question: "Does it match?" }] as never);
    expect(SYSTEM_PROMPT).toContain("A user asked for a 3D asset and wrote a brief and a rubric.");
    expect(block).toContain("The user's brief:");
    expect(`${SYSTEM_PROMPT}\n${block}`).not.toMatch(new RegExp(["hir" + "er", "pa" + "id", "pay" + "ment"].join("|"), "i"));
  });

  it("has no job-letter, plan or payment wording in any tracked text file", () => {
    const hits = tracked().flatMap((name) => readFileSync(join(REPO, name), "utf8").split("\n").flatMap((line, index) => (TRACE.test(line) ? [`${name}:${index + 1}`] : [])));
    expect(hits).toEqual([]);
    expect(readFileSync(join(REPO, "docs/DESIGN.md"), "utf8")).toMatch(/Job object `ProcessMemoryLimit`/);
    expect(readFileSync(join(REPO, "bridge/tests/limits_doc.py"), "utf8")).toContain("## Known gaps");
  });

  it("makes the rules script fail on the words, case-insensitively with file:line, and pass technical terms", () => {
    for (const word of ["hir" + "er", "Paid" + " Work", "paid" + " job"]) {
      const ran = runRules(`fine\nthe ${word.toUpperCase()} said\n`);
      expect(ran.code, word).toBe(1);
      expect(ran.output, word).toContain("notes.md:2:");
    }
    const technical = runRules("Job object limits, a worker process, tree-batch workers, hire a person, the hired.\n");
    expect(technical.code, technical.output).toBe(0);
  });
});
