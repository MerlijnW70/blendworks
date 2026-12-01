import { resolve } from "node:path";
import { readPlan } from "./lib/ci-plan.js";
import { parseShard } from "./lib/shard.js";
import { defaultOptions, smoke, summaryLine, SCENES } from "./lib/smoke-scenes.js";
import { plannedSeconds, refreshSmokeDurations, rememberSceneSeconds, sceneShard, smokeDurations } from "./lib/smoke-shards.js";

const USAGE = `usage: npm run smoke:scenes -- [--update] [--scene <name>]... [--shard i/N] [--plan <ci plan file>] [--out <dir>] [--device cpu|gpu|auto] | --refresh-durations <folder>; scenes: ${SCENES.map((scene) => scene.name).join(", ")}`;
const options = defaultOptions();
const chosen = [];
const argv = process.argv.slice(2);
let shard;
let refresh;
let planned = false;
let problem;
for (let at = 0; at < argv.length && problem === undefined; at += 1) {
  const argument = argv[at];
  const value = argv[at + 1];
  if (argument === "--update") options.update = true;
  else if (["--scene", "--out", "--device", "--shard", "--refresh-durations", "--plan"].includes(argument) && value !== undefined && !value.startsWith("--")) {
    at += 1;
    if (argument === "--scene") chosen.push(value);
    if (argument === "--plan") {
      chosen.push(...readPlan(resolve(value)).scenes);
      planned = true;
    }
    if (argument === "--out") options.out = resolve(value);
    if (argument === "--device") options.env = { ...options.env, BLENDWORKS_DEVICE: value };
    if (argument === "--refresh-durations") refresh = resolve(value);
    if (argument === "--shard") {
      const parsed = parseShard(value);
      if (typeof parsed === "string") problem = parsed;
      else shard = parsed;
    }
  } else problem = `unknown or incomplete argument ${argument}`;
}
for (const name of chosen) if (!SCENES.some((scene) => scene.name === name)) problem = `unknown scene ${name}`;
if (problem !== undefined) {
  console.error(`${problem}\n${USAGE}`);
  process.exitCode = 2;
} else if (refresh !== undefined) {
  const { written, missing } = refreshSmokeDurations(refresh, SCENES);
  console.log(`scripts/smoke-durations.json: ${Object.keys(written).length} scenes measured${missing.length > 0 ? `, no time for ${missing.join(", ")}` : ""}`);
  process.exitCode = missing.length > 0 ? 1 : 0;
} else {
  const universe = chosen.length > 0 || planned ? SCENES.filter((scene) => chosen.includes(scene.name)) : SCENES;
  const durations = smokeDurations();
  options.scenes = shard === undefined ? universe : sceneShard(universe, durations, shard);
  if (shard !== undefined) console.log(`smoke shard ${shard.index}/${shard.count}: ${options.scenes.map((scene) => scene.name).join(", ") || "no scenes"}; planned ${Math.round(plannedSeconds(options.scenes, universe, durations))} s`);
  const results = await smoke(options);
  if (shard !== undefined) rememberSceneSeconds(results);
  console.log(summaryLine(results));
  process.exitCode = results.every((result) => result.passed) ? 0 : 1;
}
