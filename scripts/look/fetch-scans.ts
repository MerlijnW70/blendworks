import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { Library } from "../../src/mcp/library/index.js";
import { Workspace } from "../../src/mcp/workspace.js";

interface ScanEntry {
  id: string;
}

interface Registry {
  resolution: string;
  species: Record<string, ScanEntry>;
  bark: Record<string, ScanEntry>;
  radial: Record<string, ScanEntry>;
}

const here = dirname(fileURLToPath(import.meta.url));
const registryPath = join(here, "..", "..", "bridge", "blendworks_bridge", "packs", "materials", "timber_scans.json");
const registry = JSON.parse(readFileSync(registryPath, "utf8")) as Registry;
const folder = process.argv[2];
if (folder === undefined) {
  console.error("usage: tsx scripts/look/fetch-scans.ts <workspace folder>");
  process.exit(2);
}
const workspace = Workspace.open(folder);
const library = new Library({ workspace });
const noBridge = { commands: new Set<string>(), request: async () => ({}) };
const ids = [...new Set([...Object.values(registry.species), ...Object.values(registry.radial), ...Object.values(registry.bark)].map((entry) => entry.id))];
let failed = 0;
for (const id of ids) {
  const result = await library.call("library_download", { id, resolution: registry.resolution, maps: ["Diffuse", "Rough", "Displacement"] }, noBridge as never);
  const text = result.content.map((item) => ("text" in item ? item.text : "")).join("");
  if (result.isError) failed += 1;
  console.log(`${result.isError ? "failed" : "ok"} ${id}${result.isError ? `: ${text.slice(0, 200)}` : ""}`);
}
process.exitCode = failed > 0 ? 1 : 0;
