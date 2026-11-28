import { resolve } from "node:path";
import { defaultOptions, smoke, summaryLine, SCENES } from "./lib/smoke-scenes.js";

const USAGE = `usage: npm run smoke:scenes -- [--update] [--scene <name>]... [--out <dir>] [--device cpu|gpu|auto]; scenes: ${SCENES.map((scene) => scene.name).join(", ")}`;
const options = defaultOptions();
const chosen = [];
const argv = process.argv.slice(2);
let problem;
for (let at = 0; at < argv.length && problem === undefined; at += 1) {
  const argument = argv[at];
  const value = argv[at + 1];
  if (argument === "--update") options.update = true;
  else if (["--scene", "--out", "--device"].includes(argument) && value !== undefined && !value.startsWith("--")) {
    at += 1;
    if (argument === "--scene") chosen.push(value);
    if (argument === "--out") options.out = resolve(value);
    if (argument === "--device") options.env = { ...options.env, BLENDWORKS_DEVICE: value };
  } else problem = `unknown or incomplete argument ${argument}`;
}
for (const name of chosen) if (!SCENES.some((scene) => scene.name === name)) problem = `unknown scene ${name}`;
if (problem !== undefined) {
  console.error(`${problem}\n${USAGE}`);
  process.exitCode = 2;
} else {
  if (chosen.length > 0) options.scenes = SCENES.filter((scene) => chosen.includes(scene.name));
  const results = await smoke(options);
  console.log(summaryLine(results));
  process.exitCode = results.every((result) => result.passed) ? 0 : 1;
}
