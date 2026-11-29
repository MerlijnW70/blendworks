import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { BASELINE_PATH, checkBoundaries, readBaseline } from "./lib/boundaries.js";
import { repoRoot } from "./lib/paths.js";

const check = checkBoundaries();
console.log(check.text);
const update = process.argv.includes("--update");
const failures = update ? check.problems : [...check.problems, ...check.stale];
for (const line of failures) console.error(line);
if (failures.length > 0) process.exit(1);
if (update || readBaseline() === undefined) {
  const path = join(repoRoot, BASELINE_PATH);
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, `${JSON.stringify({ violations: check.result.violations, coreBudget: check.size }, null, 2)}\n`);
  console.log(`wrote ${BASELINE_PATH}`);
}
