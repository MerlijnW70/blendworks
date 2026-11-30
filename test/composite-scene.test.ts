import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { PACKS_FOLDER } from "../scripts/lib/boundaries.js";
import { repoRoot } from "../scripts/lib/paths.js";
import { SCENES } from "../scripts/lib/smoke-scenes.js";
import { sceneShards, smokeDurations } from "../scripts/lib/smoke-shards.js";

const NATURE_PACKS = ["terrain", "rocks", "trees", "forest", "cover", "sky", "liquids"];
const SCENE = "rainy-valley";

function packOfCommand(): Map<string, string> {
  const folder = join(repoRoot, PACKS_FOLDER);
  const owners = new Map<string, string>();
  for (const pack of readdirSync(folder)) {
    let text: string;
    try {
      text = readFileSync(join(folder, pack, "pack.toml"), "utf8");
    } catch {
      continue;
    }
    const listed = /^commands\s*=\s*\[([^\]]*)\]/m.exec(text)?.[1] ?? "";
    for (const match of listed.matchAll(/"([a-z_]+)"/g)) owners.set(match[1] ?? "", pack);
  }
  return owners;
}

function sceneSource(): string {
  const script = SCENES.find((scene) => scene.name === SCENE)?.script ?? "";
  return [script, "scenes/scene_kit.py"].map((path) => readFileSync(join(repoRoot, path), "utf8")).join("\n");
}

describe("the composite landscape", () => {
  it("is a smoke scene with a committed reference and a measured time on a smoke shard", () => {
    expect(SCENES.map((scene) => scene.name)).toContain(SCENE);
    expect(readFileSync(join(repoRoot, "scripts", "smoke-references", `${SCENE}.json`), "utf8")).toContain(`"scene": "${SCENE}"`);
    expect(smokeDurations()[SCENE]).toBeGreaterThan(0);
    expect(sceneShards(SCENES, smokeDurations(), 3).filter((shard) => shard.some((scene) => scene.name === SCENE))).toHaveLength(1);
  });

  it("builds from a command of every nature pack and sets the weather once, after every pack has placed its part", () => {
    const owners = packOfCommand();
    const source = sceneSource();
    const called = [...source.matchAll(/cmd\("([a-z_]+)"/g)].map((match) => match[1] ?? "");
    const packs = new Set(called.map((name) => owners.get(name)).filter((pack): pack is string => pack !== undefined));
    expect(NATURE_PACKS.filter((pack) => !packs.has(pack))).toEqual([]);
    const main = source.slice(source.indexOf("def main():"));
    const steps = [...main.matchAll(/cmd\("([a-z_]+)"/g)].map((match) => match[1] ?? "");
    expect(steps.filter((name) => name === "weather")).toHaveLength(1);
    expect(steps.filter((name) => name === "atmosphere")).toHaveLength(0);
    expect(steps.indexOf("weather")).toBeGreaterThan(steps.indexOf("ground_cover"));
    expect(main).toContain("one_world_and_ground(report)");
  });
});
