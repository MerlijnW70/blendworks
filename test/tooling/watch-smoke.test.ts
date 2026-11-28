import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { parseWatchArgs, watch, type WatchOptions } from "../../scripts/lib/watch.js";
import { scratch } from "./probes.js";

const CHECK = `console.log("passed in 0:01");\n`;

const SMOKE = `import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
const out = process.argv[process.argv.indexOf("--out") + 1];
mkdirSync(join(out, "pond"), { recursive: true });
writeFileSync(join(out, "pond", "pond.png"), "png");
const good = readFileSync("smoke-state.txt", "utf8").trim() === "good";
console.log(good ? "smoke pass 1 scenes 3 s" : "smoke FAIL pond");
process.exitCode = good ? 0 : 1;
`;

function git(cwd: string, ...args: string[]): string {
  return execFileSync("git", ["-c", "user.email=watch@example.invalid", "-c", "user.name=watch", ...args], { cwd, encoding: "utf8" }).trim();
}

function fixture(): string {
  const repo = scratch("watch-smoke-repo");
  git(repo, "init", "--quiet", "--initial-branch=main");
  writeFileSync(join(repo, "package.json"), JSON.stringify({ name: "watched", private: true, scripts: { check: "node check.mjs" } }));
  writeFileSync(join(repo, "check.mjs"), CHECK);
  writeFileSync(join(repo, "smoke.mjs"), SMOKE);
  writeFileSync(join(repo, "smoke-state.txt"), "good\n");
  git(repo, "add", "-A");
  git(repo, "commit", "--quiet", "-m", "a commit");
  return repo;
}

describe("check:watch with the smoke scenes", () => {
  it("runs the smoke scenes after the check of each commit and writes their line, result and renders next to the result files", async () => {
    const repo = fixture();
    const out = scratch("watch-smoke-out");
    const options: WatchOptions = { repo, branch: "main", out, intervalMs: 1000, once: true, command: ["npm", "run", "check"], idleSlots: undefined, smoke: ["node", "smoke.mjs", "--"] };
    const [passed] = await watch(options, async () => undefined, () => undefined);
    expect(passed?.passed).toBe(true);
    expect(passed?.smoke).toMatchObject({ passed: true, line: "smoke pass 1 scenes 3 s" });
    expect(existsSync(join(out, "results", `${passed?.commit}.smoke`, "pond", "pond.png"))).toBe(true);
    expect(JSON.parse(readFileSync(join(out, "results", `${passed?.commit}.json`), "utf8")).smoke.line).toBe("smoke pass 1 scenes 3 s");
    writeFileSync(join(repo, "smoke-state.txt"), "bad\n");
    git(repo, "commit", "--quiet", "-am", "a commit that breaks a scene");
    const [broken] = await watch(options, async () => undefined, () => undefined);
    expect(broken?.passed).toBe(true);
    expect(broken?.smoke).toMatchObject({ passed: false, line: "smoke FAIL pond" });
    const status = readFileSync(join(out, "status.log"), "utf8").trim().split("\n");
    expect(status).toHaveLength(4);
    expect(status[1]).toMatch(/ smoke pass 1 scenes 3 s$/);
    expect(status[3]).toMatch(/ smoke FAIL pond$/);
  }, 120_000);

  it("runs the smoke scenes by default and skips them with --no-smoke", () => {
    expect(parseWatchArgs([])).toMatchObject({ smoke: ["npm", "run", "smoke:scenes", "--"] });
    expect(parseWatchArgs(["--no-smoke"])).toMatchObject({ smoke: undefined });
  });
});
