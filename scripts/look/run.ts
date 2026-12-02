import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { blenderPath } from "../../src/blender.js";
import { runBlender } from "../lib/run.js";

const here = dirname(fileURLToPath(import.meta.url));
const [first, ...rest] = process.argv.slice(2);
const script = first === "scene" ? join(here, "..", "..", "scenes", `${rest.shift()}.py`) : join(here, "look.py");
const args = first === "scene" ? rest : [first ?? "", ...rest];
const result = await runBlender(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", script, "--", ...args], {
  label: "look",
  onSpawn: (pid) => console.log(`blender pid ${pid}`),
  onStdout: (chunk) => {
    for (const line of chunk.toString().split("\n")) if (line.startsWith("look ") || line.startsWith("ok ")) console.log(line);
  },
});
if (result.code !== 0) console.error(result.stderr.slice(-4000));
console.log(`exit ${result.code} after ${result.seconds.toFixed(1)} s, waited ${result.waitedSeconds.toFixed(1)} s`);
process.exitCode = result.code ?? 1;
