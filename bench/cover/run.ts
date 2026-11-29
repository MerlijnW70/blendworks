// Times the showcase scenes' bridge commands on a checkout, with a profile of ground_cover and meadow_fields, one Blender
// run per scene and profile. Run: npx tsx bench/cover/run.ts [--checkout <dir>] [--out <dir>] [--profiles smoke,final]
// [--timing-only]; then python bench/cover/stages.py <out> prints the per-stage table.
import { mkdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { checkedBlender } from "../../scripts/lib/blender-check.js";
import { cacheRoot, ensureCacheRoot, repoRoot } from "../../scripts/lib/paths.js";
import { runBlender } from "../../scripts/lib/run.js";

const SCENES = ["dawn_pond", "river_closeup", "golden_hour_oak", "liquid_lake"];
const args = process.argv.slice(2);
const option = (name: string, fallback: string): string => {
  const index = args.indexOf(name);
  return index >= 0 && index + 1 < args.length ? (args[index + 1] as string) : fallback;
};
const root = ensureCacheRoot(cacheRoot());
const checkout = resolve(option("--checkout", repoRoot));
const out = resolve(option("--out", join(root, "bench-cover")));
const profiles = option("--profiles", "smoke,final").split(",");
const blender = checkedBlender(root);
const script = join(repoRoot, "bench", "cover", "profile_scene.py");
for (const profile of profiles) {
  for (const scene of SCENES) {
    const folder = join(out, `${scene}-${profile}`);
    mkdirSync(folder, { recursive: true });
    const env = { ...process.env, BLENDWORKS_SHOT_SAMPLES: "1", ...(args.includes("--timing-only") ? { BLENDWORKS_TIMING_ONLY: "1" } : {}) };
    const run = await runBlender(blender.path, ["--background", "--factory-startup", "--python-exit-code", "1", "--python", script, "--", checkout, join(checkout, "docs", "examples", `${scene}.py`), folder, profile], { root, label: `bench-cover ${scene} ${profile}`, env, timeoutMs: 60 * 60 * 1000 });
    if (run.code !== 0) {
      console.error(run.stdout.slice(-4000), run.stderr.slice(-4000));
      process.exit(1);
    }
    console.log(run.stdout.split("\n").find((line) => line.startsWith("PROFILED")) ?? `${scene} ${profile} done`);
  }
}
