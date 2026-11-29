import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { repoRoot } from "./paths.js";

export const BLENDER_MARKER = "useBlenderSlot(";

export type TestSet = { plain: string[]; blender: string[]; bridge: string[] };

function listTests(directory: string, prefix: string): string[] {
  const folder = join(repoRoot, directory);
  if (!existsSync(folder)) return [];
  const out: string[] = [];
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    const path = `${prefix}${entry.name}`;
    if (entry.isDirectory()) out.push(...listTests(`${directory}/${entry.name}`, `${path}/`));
    else if (entry.name.endsWith(".test.ts")) out.push(path);
  }
  return out.sort();
}

export function discoverTests(): TestSet {
  const all = listTests("test", "test/");
  const blender = all.filter((file) => readFileSync(join(repoRoot, file), "utf8").includes(BLENDER_MARKER));
  const bridgeFolder = join(repoRoot, "bridge", "tests");
  const bridge = existsSync(bridgeFolder) ? readdirSync(bridgeFolder).filter((name) => /^test_.*\.py$/.test(name)).sort() : [];
  return { plain: all.filter((file) => !blender.includes(file)), blender, bridge };
}

