import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { startHeadlessSession } from "../src/mcp/headless.js";
import { repoRoot } from "./lib/paths.js";
import { differences, liveListing, readSnapshot, serialise, SNAPSHOT_PATH, UPDATE_COMMAND } from "./lib/tool-listing.js";

const listed = await liveListing((headless) => startHeadlessSession(headless));
if (process.argv.includes("--update")) {
  writeFileSync(join(repoRoot, SNAPSHOT_PATH), serialise(listed));
  console.log(`wrote ${listed.length} tools to ${SNAPSHOT_PATH}`);
} else {
  const found = differences(readSnapshot(), listed);
  for (const line of found) console.error(line);
  if (found.length > 0) console.error(`the listing changed; if that is intended, run ${UPDATE_COMMAND}`);
  else console.log(`${listed.length} tools match ${SNAPSHOT_PATH}`);
  process.exit(found.length > 0 ? 1 : 0);
}
process.exit(0);
