import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import * as sandbox from "../../scripts/lib/sandbox.js";
import { freshDir } from "../judge/helpers.js";

const REPO = resolve(import.meta.dirname, "../..");
const NAMES = ["sol" + "ive", "intent" + "-engine", "es" + "crow"];
const FORBIDDEN = new RegExp(NAMES.join("|"), "i");

function tracked(): string[] {
  return execFileSync("git", ["ls-files", "-z"], { cwd: REPO, encoding: "utf8" }).split("\0").filter((name) => name !== "" && existsSync(join(REPO, name)));
}

function runRules(files: Record<string, string>) {
  const folder = freshDir("neutral-names", "rules");
  mkdirSync(join(folder, "src"), { recursive: true });
  writeFileSync(join(folder, "package.json"), JSON.stringify({ dependencies: {}, devDependencies: {} }));
  for (const [name, text] of Object.entries(files)) writeFileSync(join(folder, name), text);
  execFileSync("git", ["init", "-q"], { cwd: folder });
  execFileSync("git", ["add", "-A"], { cwd: folder });
  const ran = spawnSync(process.execPath, [join(REPO, "scripts/rules.mjs")], { cwd: folder, encoding: "utf8" });
  return { code: ran.status, output: `${ran.stdout}${ran.stderr}` };
}

describe("the repository names no marketplace", () => {
  it("has no judge command builder: no script, no module, no package script", () => {
    expect(existsSync(join(REPO, "scripts/judge-command.mjs"))).toBe(false);
    expect(existsSync(join(REPO, "scripts/lib/judge-command.ts"))).toBe(false);
    const scripts = JSON.parse(readFileSync(join(REPO, "package.json"), "utf8")).scripts as Record<string, string>;
    expect(Object.keys(scripts).filter((name) => name.startsWith("judge:"))).toEqual(["judge:image"]);
  });

  it("keeps the sandbox helpers under neutral names", () => {
    const names = Object.keys(sandbox);
    expect(names).toEqual(expect.arrayContaining(["sandboxDockerArgs", "SANDBOX_ROOT", "SANDBOX_PIDS", "SANDBOX_NOFILE", "SANDBOX_USER", "BOX", "DIGESTED", "JOB_DEFAULTS", "RETRY_EXIT"]));
    expect(names.filter((name) => FORBIDDEN.test(name))).toEqual([]);
  });

  it("names no forbidden marketplace term in any tracked file, DESIGN.md included", () => {
    const hits = tracked()
      .filter((name) => !/\.(png|jpg|glb|bin|ktx2|zip|gz|wasm|exr|hdr|lock)$/.test(name))
      .flatMap((name) => readFileSync(join(REPO, name), "utf8").split("\n").flatMap((line, index) => (FORBIDDEN.test(line) ? [`${name}:${index + 1}`] : [])));
    expect(hits).toEqual([]);
    expect(readFileSync(join(REPO, "docs/DESIGN.md"), "utf8")).toMatch(/docker run --rm --network none/);
  });

  it("makes the rules script fail on each name, case-insensitively, naming the file and line", () => {
    for (const name of NAMES) {
      const ran = runRules({ "notes.md": `fine\nvia ${name.toUpperCase()} here\n` });
      expect(ran.code, name).toBe(1);
      expect(ran.output, name).toContain("notes.md:2:");
    }
    const clean = runRules({ "notes.md": "fine\n" });
    expect(clean.code, clean.output).toBe(0);
  });
});
