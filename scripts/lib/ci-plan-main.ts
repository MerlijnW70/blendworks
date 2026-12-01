import { execFileSync } from "node:child_process";
import { appendFileSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { gitChanges, type Selection, selectAffected, workingRepo } from "./affected.js";
import { fullScope, MAIN_REF, resolveBase, scopeLines } from "./ci-base.js";
import { chooseMode, type CiEvent, outputLines, planCi, summaryLines } from "./ci-plan.js";
import { cacheRoot, repoRoot } from "./paths.js";
import { currentDurations, currentSelection } from "./shard.js";
import { SCENES } from "./smoke-list.js";
import { smokeDurations } from "./smoke-shards.js";

export function eventFromEnv(env: NodeJS.ProcessEnv, root: string = repoRoot): CiEvent {
  const sha = env.HEAD_SHA !== undefined && env.HEAD_SHA !== "" ? env.HEAD_SHA : "HEAD";
  const message = execFileSync("git", ["log", "-1", "--format=%B", sha], { cwd: root, encoding: "utf8" });
  return { event: env.GITHUB_EVENT_NAME ?? "local", ref: env.GITHUB_REF ?? "", inputFull: env.FULL_INPUT === "true", message };
}

export function ciPlanMain(argv: string[], env: NodeJS.ProcessEnv = process.env): number {
  const at = argv.indexOf("--out");
  const out = at >= 0 && argv[at + 1] !== undefined ? (argv[at + 1] as string) : join(cacheRoot(), "ci-plan.json");
  const choice = chooseMode(eventFromEnv(env));
  const scope = choice.mode === "affected" ? resolveBase(env.BASE_REF !== undefined && env.BASE_REF !== "" ? env.BASE_REF : MAIN_REF) : fullScope();
  const base = scope.base;
  let selection: Selection | undefined;
  if (base !== undefined) {
    selection = selectAffected(gitChanges(base, repoRoot, "HEAD"), workingRepo(base));
  }
  const all = currentSelection();
  const plan = planCi({ choice, base, all, selection, scenes: SCENES, durations: currentDurations(), smokeDurations: smokeDurations() });
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, `${JSON.stringify(plan, null, 1)}\n`);
  const summary = [...summaryLines(plan, all, SCENES, selection), "", ...scopeLines(scope)];
  console.log(summary.join("\n"));
  if (env.GITHUB_OUTPUT !== undefined && env.GITHUB_OUTPUT !== "") appendFileSync(env.GITHUB_OUTPUT, `${[...outputLines(plan), `scope=${JSON.stringify(scope)}`].join("\n")}\n`);
  if (env.GITHUB_STEP_SUMMARY !== undefined && env.GITHUB_STEP_SUMMARY !== "") appendFileSync(env.GITHUB_STEP_SUMMARY, `${summary.join("\n")}\n`);
  return 0;
}
