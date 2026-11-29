import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { docProblems, projectPaths } from "../../scripts/lib/doc-guard.mjs";
import { freshDir } from "../judge/helpers.js";

const REPO = resolve(import.meta.dirname, "../..");

function runRules(files: Record<string, string>, commit: boolean) {
  const folder = freshDir("doc-guard", "rules");
  writeFileSync(join(folder, "package.json"), JSON.stringify({ dependencies: {}, devDependencies: {} }));
  for (const [name, text] of Object.entries(files)) {
    mkdirSync(dirname(join(folder, name)), { recursive: true });
    writeFileSync(join(folder, name), text);
  }
  execFileSync("git", ["init", "-q"], { cwd: folder });
  if (commit) execFileSync("git", ["add", "-A"], { cwd: folder });
  const ran = spawnSync(process.execPath, [join(REPO, "scripts/rules.mjs")], { cwd: folder, encoding: "utf8" });
  return { code: ran.status, output: `${ran.stdout}${ran.stderr}` };
}

describe("the rules guard against documents", () => {
  it("fails a file under docs/ and a markdown file outside the four allowed", () => {
    const failed = runRules({ "docs/notes.txt": "x", "NOTES.md": "x", "src/guide.md": "x" }, true);
    expect(failed.code).toBe(1);
    expect(failed.output).toContain("docs/notes.txt: a docs folder is not allowed");
    expect(failed.output).toContain("NOTES.md: markdown is allowed only as");
    expect(failed.output).toContain("src/guide.md: markdown is allowed only as");
  });

  it("sees a new file before it is added to git", () => {
    const failed = runRules({ "docs/new.json": "{}" }, false);
    expect(failed.code).toBe(1);
    expect(failed.output).toContain("docs/new.json: a docs folder is not allowed");
  });

  it("passes the readme, the contributing guide, the security policy and the licence", () => {
    expect(docProblems(["README.md", "CONTRIBUTING.md", "SECURITY.md", "LICENSE.md", "LICENSE", "src/a.ts"])).toEqual([]);
  });

  it("finds no document in this repository", () => {
    expect(docProblems(projectPaths(REPO))).toEqual([]);
  });
});
