import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { failingInLog, introduced, mainCommits, type RedRun, replayCommit, replayLines, type ReplayRow } from "./affected-replay.js";
import { workingRepo } from "./affected.js";
import { simulateBodies, simulationLines, totalsOf } from "./affected-simulate.js";
import { cacheRoot, repoRoot } from "./paths.js";
import { currentDurations } from "./shard.js";
import { SCENES } from "./smoke-list.js";

export const RED_RUNS = join(repoRoot, "scripts", "ci-red-runs.json");

function option(argv: string[], name: string): string | undefined {
  const at = argv.indexOf(name);
  return at >= 0 ? argv[at + 1] : undefined;
}

function git(args: string[]): string {
  return execFileSync("git", args, { cwd: repoRoot, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
}

function has(commit: string): boolean {
  try {
    git(["cat-file", "-e", `${commit}^{commit}`]);
    return true;
  } catch {
    return false;
  }
}

export function collectRedRuns(repo: string): RedRun[] {
  const listed = JSON.parse(execFileSync("gh", ["run", "list", "-R", repo, "--workflow", "check.yml", "--status", "failure", "-L", "500", "--json", "databaseId,headSha,headBranch"], { encoding: "utf8" })) as { databaseId: number; headSha: string; headBranch: string }[];
  return listed.map((run) => ({ run: run.databaseId, branch: run.headBranch, commit: run.headSha, failing: failingInLog(execFileSync("gh", ["run", "view", String(run.databaseId), "-R", repo, "--log-failed"], { encoding: "utf8", maxBuffer: 512 * 1024 * 1024 })) })).filter((run) => run.failing.length > 0);
}

export function replayAll(red: RedRun[], count: number, since: string | undefined, log: (line: string) => void): ReplayRow[] {
  const failingAt = (commit: string): RedRun[] => red.filter((run) => run.commit === commit);
  const merged = (runs: RedRun[]): string[] => [...new Set(runs.flatMap((run) => run.failing))].sort();
  const plan = new Map<string, string>();
  for (const commit of mainCommits(count, since)) plan.set(commit, git(["rev-parse", `${commit}^`]));
  for (const run of red) {
    if (plan.has(run.commit)) continue;
    if (!has(run.commit)) {
      log(`skip red run ${run.run}: commit ${run.commit.slice(0, 7)} is not in this clone; fetch it first`);
      continue;
    }
    plan.set(run.commit, git(["merge-base", run.commit, "main"]));
  }
  const rows: ReplayRow[] = [];
  for (const [commit, base] of plan) {
    const runs = failingAt(commit);
    const failing = introduced(merged(runs), merged(failingAt(base)));
    rows.push(replayCommit(commit, base, failing, runs.map((run) => run.run)));
  }
  return rows;
}

function totalsLine(): string {
  const totals = totalsOf(workingRepo("HEAD"), currentDurations());
  return `totals today: ${totals.unit} unit test files without Blender (always run), ${totals.blender.length} Blender vitest files, ${totals.bridge.length} bridge test files, ${SCENES.length} smoke scenes; ${Math.round(totals.seconds)} s of Blender test work`;
}

export function replayMain(argv: string[]): number {
  if (argv.includes("--simulate")) {
    for (const line of [totalsLine(), ...simulationLines(simulateBodies(workingRepo("HEAD"), currentDurations()))]) console.log(line);
    return 0;
  }
  const path = option(argv, "--red") ?? RED_RUNS;
  if (argv.includes("--collect")) {
    const repo = option(argv, "--repo");
    if (repo === undefined) {
      console.error("--collect needs --repo <owner/name>");
      return 2;
    }
    const red = collectRedRuns(repo);
    writeFileSync(path, `${JSON.stringify(red, null, 1)}\n`);
    console.log(`${path}: ${red.length} red runs with failing test files or scenes`);
    return 0;
  }
  const red = existsSync(path) ? (JSON.parse(readFileSync(path, "utf8")) as RedRun[]) : [];
  const rows = replayAll(red, Number(option(argv, "--count") ?? 40), option(argv, "--since"), (line) => console.log(line));
  for (const line of replayLines(rows, totalsLine())) console.log(line);
  const out = option(argv, "--out") ?? join(cacheRoot(), "affected-replay.json");
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, `${JSON.stringify(rows, null, 1)}\n`);
  console.log(`results: ${out}`);
  return rows.some((row) => row.missed.length > 0) ? 1 : 0;
}
