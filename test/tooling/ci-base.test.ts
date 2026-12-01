import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { beforeAll, describe, expect, it } from "vitest";
import { MAIN_REF, resolveBase, scopeLines } from "../../scripts/lib/ci-base.js";
import { verdict } from "../../scripts/lib/ci-result.js";
import { scratch } from "./probes.js";

let root = "";
const commits: Record<string, string> = {};

function git(...args: string[]): string {
  return execFileSync("git", args, { cwd: root, encoding: "utf8" }).trim();
}

function commit(name: string): string {
  writeFileSync(join(root, `${name}.txt`), name);
  git("add", "-A");
  git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "--quiet", "-m", name);
  return git("rev-parse", "HEAD");
}

describe("the base of an affected run", () => {
  beforeAll(() => {
    root = scratch("ci-base");
    git("init", "--quiet", "-b", "main");
    commits.main = commit("main");
    git("update-ref", `refs/remotes/${MAIN_REF}`, commits.main);
    git("checkout", "--quiet", "-b", "other");
    commits.other = commit("other");
    git("checkout", "--quiet", "main");
    git("checkout", "--quiet", "-b", "change");
    commits.change = commit("change");
    git("branch", "stacked", commits.change);
    commits.head = commit("head");
  });

  it("is the merge base with main by default, and that run is a proof", () => {
    const scope = resolveBase(MAIN_REF, root);
    expect(scope).toEqual({ mode: "affected", compared: MAIN_REF, base: commits.main, mainBase: commits.main, proof: true });
    expect(scopeLines(scope).join("\n")).not.toContain("not a proof run");
  });

  it("may be another ancestor of HEAD, and then the verdict and the summary say it is not a proof run", () => {
    const scope = resolveBase("stacked", root);
    expect(scope).toMatchObject({ base: commits.change, mainBase: commits.main, proof: false });
    const lines = verdict(["success", "success"], "2026-01-01T10:00:00Z", Date.parse("2026-01-01T10:05:00Z"), scope).lines.join("\n");
    expect(lines).toContain(`mode affected: base ${commits.change?.slice(0, 12)}, from stacked`);
    expect(lines).toContain(`not a proof run: the base is not the merge base with main (${commits.main?.slice(0, 12)})`);
  });

  it("is refused when it is not an ancestor of HEAD", () => {
    expect(() => resolveBase("other", root)).toThrow(/is not an ancestor of HEAD/);
    expect(() => resolveBase("no-such-branch", root)).toThrow(/is no commit/);
  });
});
