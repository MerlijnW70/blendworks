import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { freshDir } from "./judge/helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { workBudget } from "./setup/work-clock.js";

useBlenderSlot();

type Population = { name: string; count: number; params?: { species?: string[] } };
type Summary = { hash: string; cover: { populations: Population[] } };

function build(name: string): Summary {
  const out = freshDir(name);
  execFileSync(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", "scenes/grass_patch.py", "--", out, "none"], { stdio: "pipe", env: { ...process.env, BLENDWORKS_DEVICE: "cpu" } });
  return JSON.parse(readFileSync(join(out, "summary.json"), "utf8")) as Summary;
}

describe("the grass patch scene", workBudget(600_000), () => {
  it("builds the same objects twice from the meadow preset, with every grass form and forb present", () => {
    const first = build("grass-patch-a");
    const second = build("grass-patch-b");
    expect(second.hash).toBe(first.hash);
    const counts = Object.fromEntries(first.cover.populations.map((population) => [population.name, population.count]));
    for (const name of ["short_grass", "tall_grass", "thatch", "red_clover", "ribwort_plantain"]) expect(counts[name], name).toBeGreaterThan(0);
    expect(counts.sedges ?? 0).toBe(0);
  });
});
