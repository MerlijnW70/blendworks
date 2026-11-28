import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { freshDir } from "../judge/helpers.js";

const REPO = resolve(import.meta.dirname, "../..");

function lines(count: number, line: string): string {
  return Array.from({ length: count }, () => line).join("\n");
}

function runRules(files: Record<string, string>) {
  const folder = freshDir("size-rule", "rules");
  writeFileSync(join(folder, "package.json"), JSON.stringify({ dependencies: {}, devDependencies: {} }));
  for (const [name, text] of Object.entries(files)) {
    mkdirSync(dirname(join(folder, name)), { recursive: true });
    writeFileSync(join(folder, name), text);
  }
  execFileSync("git", ["init", "-q"], { cwd: folder });
  execFileSync("git", ["add", "-A"], { cwd: folder });
  const ran = spawnSync(process.execPath, [join(REPO, "scripts/rules.mjs")], { cwd: folder, encoding: "utf8" });
  return { code: ran.status, output: `${ran.stdout}${ran.stderr}` };
}

describe("the 400-line limit covers every tree of code", () => {
  it("fails a 401-line Rust file in the native core and passes one of 400", () => {
    const failed = runRules({ "native/src/long.rs": lines(401, "pub fn f() {}") });
    expect(failed.code).toBe(1);
    expect(failed.output).toContain("native/src/long.rs: 401 lines, at most 400");
    expect(runRules({ "native/src/long.rs": lines(400, "pub fn f() {}") }).code).toBe(0);
  });

  it("fails long scripts, examples and benchmarks, as it does sources and tests", () => {
    const failed = runRules({
      "scripts/lib/long.ts": lines(401, "export const a = 1;"),
      "scripts/long.mjs": lines(401, "const a = 1;"),
      "docs/examples/long.py": lines(401, "a = 1"),
      "bench/long/long.py": lines(401, "a = 1"),
      "src/long.ts": lines(401, "export const a = 1;"),
      "bridge/long.py": lines(401, "a = 1"),
      "test/long.test.ts": lines(401, "export const a = 1;"),
    });
    expect(failed.code).toBe(1);
    for (const name of ["scripts/lib/long.ts", "scripts/long.mjs", "docs/examples/long.py", "bench/long/long.py", "src/long.ts", "bridge/long.py", "test/long.test.ts"]) {
      expect(failed.output).toContain(`${name}: 401 lines, at most 400`);
    }
  });

  it("leaves data files and the native build folder alone", () => {
    const passed = runRules({ "bench/data/cases.json": lines(401, "1,"), "docs/examples/README.md": lines(401, "text"), "native/target/release/build/out.rs": lines(401, "pub fn f() {}") });
    expect(passed.output).toContain("rules ok");
    expect(passed.code).toBe(0);
  });
});
