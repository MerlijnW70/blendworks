import { execFileSync } from "node:child_process";
import { discoverTests, gitChanges, type Repo, selectAffected } from "./affected.js";
import { buildGraph, type Source } from "./dep-graph.js";
import { treeSource } from "./git-tree.js";
import { repoRoot } from "./paths.js";
import { withIndirectBlender } from "./shard.js";
import type { SceneScript } from "./smoke-list.js";

export type RedRun = { run: number; branch: string; commit: string; failing: string[] };

export type ReplayRow = { commit: string; base: string; subject: string; files: number; packs: string[]; small: boolean; tests: number; blender: number; bridge: number; scenes: number; everything: boolean; failing: string[]; missed: string[]; runs: number[] };

const PACK = /^bridge\/blendworks_bridge\/packs\/(\w+)\//;
const SMALL_FILES = 10;

const RUNNER_FAIL = /Z FAIL \[[^\]]+\] (\S+)/g;
const SCENE_FAIL = /Z FAIL ([a-z0-9-]+) build /g;

export function failingInLog(log: string): string[] {
  const files = [...log.matchAll(RUNNER_FAIL)].map((match) => match[1] as string).filter((file) => /^(test\/.*\.test\.ts|bridge\/tests\/test_[^/]*\.py)$/.test(file));
  const scenes = [...log.matchAll(SCENE_FAIL)].map((match) => `scene:${match[1] as string}`);
  return [...new Set([...files, ...scenes])].sort();
}

function git(args: string[], root: string): string {
  return execFileSync("git", args, { cwd: root, encoding: "utf8", maxBuffer: 256 * 1024 * 1024, stdio: ["ignore", "pipe", "ignore"] });
}

const SCENE_LISTS = ["scripts/lib/smoke-list.ts", "scripts/lib/smoke-scenes.ts"];

export function scenesInTree(source: Source): SceneScript[] {
  for (const file of SCENE_LISTS) {
    const found = [...(source.read(file) ?? "").matchAll(/\{\s*name:\s*"([^"]+)",\s*script:\s*"([^"]+)"/g)].map((match) => ({ name: match[1] as string, script: match[2] as string }));
    if (found.length > 0) return found;
  }
  return [];
}

export function historyRepo(commit: string, base: string, root: string = repoRoot): Repo {
  const head = treeSource(commit, root);
  const before = treeSource(base, root);
  return { source: head, graph: buildGraph(head), base: (file) => before.read(file), baseSource: () => before, scenes: scenesInTree(head) };
}

export function introduced(failing: string[], atBase: string[]): string[] {
  return failing.filter((item) => !atBase.includes(item));
}

export function replayCommit(commit: string, base: string, failing: string[], runs: number[], root: string = repoRoot): ReplayRow {
  const changes = gitChanges(base, root, commit);
  const repo = historyRepo(commit, base, root);
  const selection = selectAffected(changes, repo);
  const heavy = new Set(withIndirectBlender(discoverTests(repo.source), repo.source.read).blender);
  const packs = [...new Set(changes.flatMap((change) => PACK.exec(change.file)?.[1] ?? []))].sort();
  const bridgeCode = changes.filter((change) => change.file.startsWith("bridge/blendworks_bridge/"));
  const small = changes.length < SMALL_FILES && packs.length <= 1 && bridgeCode.every((change) => PACK.test(change.file));
  const selected = new Set([...selection.vitest, ...selection.bridge, ...selection.scenes.map((scene) => `scene:${scene}`)]);
  const subject = git(["log", "-1", "--format=%s", commit], root).trim();
  return { commit, base, subject, files: changes.length, packs, small, tests: selection.vitest.length + selection.bridge.length, blender: selection.vitest.filter((file) => heavy.has(file)).length, bridge: selection.bridge.length, scenes: selection.scenes.length, everything: selection.everything, failing, missed: failing.filter((item) => !selected.has(item)), runs };
}

export function mainCommits(count: number, since: string | undefined, root: string = repoRoot): string[] {
  const recent = git(["rev-list", "--first-parent", `--max-count=${count}`, "main"], root).split("\n").filter((line) => line !== "");
  const split = since === undefined ? [] : git(["rev-list", "--first-parent", `${since}^..main`], root).split("\n").filter((line) => line !== "");
  return split.length > recent.length ? split : recent;
}

export function percentile(values: number[], share: number): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.ceil(share * sorted.length) - 1)] as number;
}

function spread(name: string, rows: ReplayRow[]): string {
  const stat = (pick: (row: ReplayRow) => number): string => `${percentile(rows.map(pick), 0.5)}/${percentile(rows.map(pick), 0.9)}`;
  return `${name}: ${rows.length} changes; median/p90 selected: Blender vitest ${stat((row) => row.blender)}, bridge ${stat((row) => row.bridge)}, scenes ${stat((row) => row.scenes)}; everything in ${rows.filter((row) => row.everything).length}`;
}

export function replayLines(rows: ReplayRow[], totals: string): string[] {
  const misses = rows.filter((row) => row.missed.length > 0);
  return [
    ...rows.map(rowLine),
    `replay: ${rows.length} changes, ${rows.filter((row) => row.failing.length > 0).length} with known failures, ${misses.length} with a failure outside the selection`,
    totals,
    spread("all", rows),
    spread(`small (one pack, under ${SMALL_FILES} files)`, rows.filter((row) => row.small)),
    spread("big", rows.filter((row) => !row.small)),
  ];
}

function rowLine(row: ReplayRow): string {
  const size = `${row.files} files${row.packs.length > 0 ? ` in ${row.packs.join(", ")}` : ""}: ${row.everything ? "everything" : `${row.blender} Blender vitest, ${row.bridge} bridge, ${row.scenes} scenes`}`;
  const red = row.failing.length === 0 ? "" : `; red ${row.runs.join(", ")}: ${row.failing.length} failing, ${row.missed.length === 0 ? "all selected" : `not selected: ${row.missed.join(", ")}`}`;
  return `${row.missed.length > 0 ? "MISS" : "ok  "} ${row.commit.slice(0, 7)} on ${row.base.slice(0, 7)} ${size}${red}  ${row.subject}`;
}
