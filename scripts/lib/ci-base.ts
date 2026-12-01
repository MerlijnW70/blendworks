import { execFileSync } from "node:child_process";
import { repoRoot } from "./paths.js";

export const MAIN_REF = "origin/main";

export type Scope = { mode: "full" | "affected"; compared: string; base: string | undefined; mainBase: string | undefined; proof: boolean };

function git(args: string[], root: string): string {
  return execFileSync("git", args, { cwd: root, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
}

function tryGit(args: string[], root: string): string | undefined {
  try {
    return git(args, root);
  } catch {
    return undefined;
  }
}

export function resolveBase(compared: string, root: string = repoRoot): Scope {
  const mainBase = tryGit(["merge-base", "HEAD", MAIN_REF], root) ?? tryGit(["merge-base", "HEAD", "main"], root);
  if (compared === MAIN_REF) {
    if (mainBase === undefined) throw new Error(`cannot find the merge base of HEAD and ${MAIN_REF}`);
    return { mode: "affected", compared, base: mainBase, mainBase, proof: true };
  }
  const base = tryGit(["rev-parse", "--verify", `${compared}^{commit}`], root);
  if (base === undefined) throw new Error(`the base ${compared} is no commit`);
  if (tryGit(["merge-base", "--is-ancestor", base, "HEAD"], root) === undefined) throw new Error(`the base ${compared} (${base.slice(0, 12)}) is not an ancestor of HEAD; an affected run only compares HEAD with one of its ancestors`);
  return { mode: "affected", compared, base, mainBase, proof: base === mainBase };
}

export function fullScope(): Scope {
  return { mode: "full", compared: "nothing: every test and scene runs", base: undefined, mainBase: undefined, proof: true };
}

export function scopeLines(scope: Scope): string[] {
  if (scope.mode === "full") return ["mode full: every test and scene ran"];
  const lines = [`mode affected: base ${scope.base?.slice(0, 12) ?? "none"}, from ${scope.compared}`];
  if (!scope.proof) lines.push(`not a proof run: the base is not the merge base with main (${scope.mainBase?.slice(0, 12) ?? "unknown"}), so tests the change since then can break were not run`);
  return lines;
}

export function readScope(text: string | undefined): Scope | undefined {
  if (text === undefined || text.trim() === "") return undefined;
  return JSON.parse(text) as Scope;
}
