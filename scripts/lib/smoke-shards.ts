import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { collectDurations, type Durations, measuredDurationsPath, readDurations } from "./durations.js";
import { cacheRoot, repoRoot } from "./paths.js";
import { fallbackSeconds, type Shard, shardLoad, splitShards } from "./shard.js";
import { type Scene, type SceneResult } from "./smoke-scenes.js";

export const SMOKE_DURATIONS = join(repoRoot, "scripts", "smoke-durations.json");

export const SHARD_LIMIT_SECONDS = 25 * 60;

export function smokeDurations(path: string = SMOKE_DURATIONS): Durations {
  return existsSync(path) ? readDurations(path) : {};
}

export function sceneShards(scenes: Scene[], durations: Durations, count: number): Scene[][] {
  const byName = new Map(scenes.map((scene) => [scene.name, scene]));
  return splitShards([...byName.keys()], durations, count).map((names) => scenes.filter((scene) => names.includes(scene.name)));
}

export function sceneShard(scenes: Scene[], durations: Durations, shard: Shard): Scene[] {
  return sceneShards(scenes, durations, shard.count)[shard.index - 1] ?? [];
}

export function plannedSeconds(shardScenes: Scene[], scenes: Scene[], durations: Durations): number {
  return shardLoad(shardScenes.map((scene) => scene.name), durations, scenes.map((scene) => scene.name));
}

export function medianSeconds(scenes: Scene[], durations: Durations): number {
  return fallbackSeconds(scenes.map((scene) => scene.name), durations);
}

export function sceneSeconds(results: SceneResult[]): Durations {
  return Object.fromEntries(results.filter((result) => result.passed).map((result) => [result.scene, Math.round((result.buildSeconds + result.renderSeconds) * 10) / 10]));
}

export function rememberSceneSeconds(results: SceneResult[], root: string = cacheRoot()): Durations {
  const path = measuredDurationsPath(root);
  const merged = { ...readDurations(path), ...sceneSeconds(results) };
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, `${JSON.stringify(merged, Object.keys(merged).sort(), 2)}\n`);
  return merged;
}

export function refreshSmokeDurations(folder: string, scenes: Scene[], path: string = SMOKE_DURATIONS): { written: Durations; missing: string[] } {
  const measured = collectDurations(folder);
  const before = smokeDurations(path);
  const written: Durations = {};
  for (const scene of scenes) {
    const seconds = measured[scene.name] ?? before[scene.name];
    if (seconds !== undefined) written[scene.name] = seconds;
  }
  writeFileSync(path, `${JSON.stringify(written, Object.keys(written).sort(), 2)}\n`);
  return { written, missing: scenes.map((scene) => scene.name).filter((name) => written[name] === undefined) };
}
