import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { freshDir } from "./judge/helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { workBudget } from "./setup/work-clock.js";

useBlenderSlot();

type Summary = {
  render: { liquids: { objects: string[]; caustics: boolean } | null };
  commands: { cmd: string }[];
};

const SMALL = {
  BLENDWORKS_SHOT_WIDTH: "64",
  BLENDWORKS_SHOT_HEIGHT: "36",
  BLENDWORKS_SHOT_SAMPLES: "2",
  BLENDWORKS_SHOT_SECONDS: "60",
  BLENDWORKS_TREE_DETAIL: "0.05",
  BLENDWORKS_TREE_VARIANTS: "1",
  BLENDWORKS_TREE_PARALLEL: "0",
  BLENDWORKS_COVER_BUDGET: "3000",
  BLENDWORKS_CLOUD_FORM: "sheet",
  BLENDWORKS_LATHE_SEGMENTS: "24",
  BLENDWORKS_DEVICE: "cpu",
  BLENDWORKS_HORIZON_TREES: "0.05",
  BLENDWORKS_HORIZON_DETAIL: "24",
  BLENDWORKS_HORIZON_FRAMES: "4",
};

type Place = {
  commands: { cmd: string }[];
  shots: { view: string; camera: string }[];
  objects: { object: string; element: string }[];
  report: {
    water: { area: number; max_depth: number; wind: { source: string }; shore: { objects: string[] } };
    river: { length: number; joins: string | null };
    stones: { count: number; wet: { objects: string[] }; highest_above_water: number; deepest_under_water: number };
    fields: { moisture: { min: number; max: number }; paths: number };
    cover: { cover: Record<string, number>; structure: { materials: string[] } };
    trees: { layers: Record<string, number>; stands: { kind: string }[] };
  };
};

function run(script: string, name: string, extra: string[] = []): { out: string; summary: Summary } {
  const out = freshDir(name);
  execFileSync(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", script, "--", out, ...extra], { env: { ...process.env, ...SMALL }, stdio: "pipe" });
  return { out, summary: JSON.parse(readFileSync(join(out, "summary.json"), "utf8")) as Summary };
}

describe("the liquid scene examples", workBudget(900_000), () => {
  it("builds the lake scene from its place plan: a river into a lake with stones at the water line, cover, woodland stands with a forest edge, hills and fair cumulus", () => {
    const { out, summary } = run("scenes/liquid_lake.py", "liquid-lake-example", ["--profile", "smoke"]);
    const place = (summary as unknown as { place: Place }).place;
    const used = new Set(place.commands.map((entry) => entry.cmd));
    for (const command of ["heightfield", "noise_displace", "weather", "liquid_body", "shore_stones", "woodland", "meadow_fields", "ground_cover", "atmosphere", "distant_land", "land_cover", "distant_forest"]) expect(used.has(command), command).toBe(true);
    for (const command of ["set_world_hdri", "library_apply", "import", "run_python"]) expect(used.has(command), command).toBe(false);
    const report = place.report;
    expect(report.water.area).toBeGreaterThan(1000);
    expect(report.water.max_depth).toBeGreaterThan(1);
    expect(report.water.wind.source).toContain("weather");
    expect(report.water.shore.objects).toContain("land");
    expect(report.river.joins).toBe("water");
    expect(report.river.length).toBeGreaterThan(60);
    expect(report.stones.count).toBeGreaterThan(50);
    expect(report.stones.wet.objects.length).toBeGreaterThan(0);
    expect(report.stones.highest_above_water).toBeLessThan(5);
    expect(report.stones.deepest_under_water).toBeLessThan(1.5);
    expect(place.shots.map((shot) => shot.camera)).toEqual(["eye", "shore", "edge", "meadow"]);
    expect(report.fields.moisture.max).toBeGreaterThan(report.fields.moisture.min + 0.3);
    expect(report.fields.paths).toBeGreaterThan(0);
    expect(report.cover.cover.short_grass).toBeGreaterThan(0);
    expect(report.cover.cover.reeds).toBeGreaterThan(0);
    expect(report.cover.structure.materials).toContain("ground");
    for (const image of ["lake.png", "rocks.png", "meadow.png", "edge.png"]) expect(statSync(join(out, image)).size).toBeGreaterThan(500);
    const renders = (summary as unknown as { renders: Record<string, Summary["render"] & { samples: { rendered: number } }> }).renders;
    expect(Object.keys(renders).sort(), "every composed view goes through render_final").toEqual(["edge", "meadow", "shore", "wide"]);
    for (const view of Object.values(renders)) expect(view.samples.rendered).toBeGreaterThan(0);
    const render = renders.wide;
    expect(render).toBeDefined();
    expect(render!.liquids!.caustics).toBe(false);
    expect(render!.liquids!.objects).toEqual(expect.arrayContaining(["lake", "river"]));
    expect(report.trees.layers.trees).toBeGreaterThan(20);
    expect(report.trees.layers.shrubs).toBeGreaterThan(20);
    expect(report.trees.stands.map((stand) => stand.kind)).toEqual(expect.arrayContaining(["forest", "copse", "hedgerow"]));
    expect(existsSync(join(out, "liquid-lake.blend"))).toBe(true);
    const traced = new Set(place.objects.map((entry) => entry.element));
    for (const element of ["a river flowing into the lake", "boulders along the shore", "woodland", "ground"]) expect(traced.has(element), element).toBe(true);
  });

  it("builds the still life by commands only: water, wine, milk, oil, honey and spilled coffee on a wooden table", () => {
    const { out, summary } = run("scenes/liquid_still_life.py", "liquid-still-life-example");
    const used = new Set(summary.commands.map((entry) => entry.cmd));
    for (const command of ["lathe", "liquid_fill", "material_procedural", "render_final"]) expect(used.has(command), command).toBe(true);
    for (const command of ["set_world_hdri", "library_apply", "import", "run_python"]) expect(used.has(command), command).toBe(false);
    expect(summary.render.liquids!.objects).toEqual(expect.arrayContaining(["water", "wine", "milk", "oil", "honey", "coffee"]));
    expect(statSync(join(out, "still-life.png")).size).toBeGreaterThan(500);
    expect(statSync(join(out, "spill.png")).size).toBeGreaterThan(500);
  });

  it("builds a row of jars of honey, one for each USDA colour class", () => {
    const { out, summary } = run("scenes/liquid_honey_classes.py", "liquid-honey-example");
    const used = summary.commands.filter((entry) => entry.cmd === "liquid_fill").length;
    expect(used).toBe(7);
    expect(summary.render.liquids!.objects.filter((name) => name.startsWith("honey_"))).toHaveLength(7);
    expect(statSync(join(out, "honey.png")).size).toBeGreaterThan(500);
  });
});
