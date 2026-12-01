import { discoverTests, type Repo, selectAffected } from "./affected.js";
import { percentile } from "./affected-replay.js";
import { type Durations } from "./durations.js";
import { pythonShape } from "./python-shape.js";
import { withIndirectBlender } from "./shard.js";

const PACK_MODULE = /^bridge\/blendworks_bridge\/packs\/(\w+)\/(?:commands\/)?(?!__init__|contributions|limits)\w+\.py$/;

export type BodyChange = { pack: string; file: string; blender: number; bridge: number; scenes: number; seconds: number; everything: boolean };

export function totalsOf(repo: Repo, durations: Durations): { unit: number; blender: string[]; bridge: string[]; seconds: number } {
  const tests = withIndirectBlender(discoverTests(repo.source), repo.source.read);
  const work = [...tests.blender, ...tests.bridge].reduce((sum, file) => sum + (durations[file] ?? 0), 0);
  return { unit: tests.vitest.length - tests.blender.length, blender: tests.blender, bridge: tests.bridge, seconds: work };
}

export function simulateBodies(repo: Repo, durations: Durations): BodyChange[] {
  const heavy = new Set(totalsOf(repo, durations).blender);
  const out: BodyChange[] = [];
  for (const file of repo.source.files) {
    const pack = PACK_MODULE.exec(file)?.[1];
    if (pack === undefined) continue;
    const fn = pythonShape(repo.source.read(file) ?? "").functions.find((item) => item.inClass === undefined && item.body.length > 1);
    if (fn === undefined) continue;
    const line = (fn.body[fn.body.length - 1] as number) + 1;
    const selection = selectAffected([{ file, status: "M", baseLines: [line], headLines: [line] }], repo);
    const blender = selection.vitest.filter((test) => heavy.has(test));
    const seconds = [...blender, ...selection.bridge].reduce((sum, test) => sum + (durations[test] ?? 0), 0);
    out.push({ pack, file, blender: blender.length, bridge: selection.bridge.length, scenes: selection.scenes.length, seconds, everything: selection.everything });
  }
  return out;
}

export function simulationLines(changes: BodyChange[]): string[] {
  const stat = (rows: BodyChange[], pick: (row: BodyChange) => number): string => `${Math.round(percentile(rows.map(pick), 0.5))}/${Math.round(percentile(rows.map(pick), 0.9))}`;
  const line = (name: string, rows: BodyChange[]): string => `${name.padEnd(10)} ${String(rows.length).padStart(3)} changes; median/p90: Blender vitest ${stat(rows, (row) => row.blender)}, bridge ${stat(rows, (row) => row.bridge)}, scenes ${stat(rows, (row) => row.scenes)}, Blender test work ${stat(rows, (row) => row.seconds)} s`;
  const packs = [...new Set(changes.map((change) => change.pack))].sort();
  return [...packs.map((pack) => line(pack, changes.filter((change) => change.pack === pack))), line("all packs", changes)];
}
