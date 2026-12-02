import { copyFileSync, readFileSync, rmSync, statSync, utimesSync } from "node:fs";
import { join } from "node:path";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { defaultOptions, SCENES, smoke, summaryLine, type Scene, type SmokeOptions } from "../scripts/lib/smoke-scenes.js";
import { freshDir } from "./judge/helpers.js";
import { BLENDER_TEST_TIMEOUT_MS } from "./setup/slot.js";
import { envelopeMs, workBudget } from "./setup/work-clock.js";

vi.setConfig({ testTimeout: envelopeMs(BLENDER_TEST_TIMEOUT_MS), hookTimeout: envelopeMs(BLENDER_TEST_TIMEOUT_MS) });

const SCRIPT = "test/fixtures/smoke/small_scene.py";

function scene(name: string, variant: string): Scene {
  return { name, script: SCRIPT, env: { SMOKE_VARIANT: variant } };
}

let references = "";
const printed: string[] = [];

function options(overrides: Partial<SmokeOptions>): SmokeOptions {
  return { ...defaultOptions(), out: freshDir("smoke-run"), references, print: (line) => printed.push(line), timeoutMs: 600_000, ...overrides };
}

describe("the smoke run", workBudget(900_000), () => {
  beforeAll(async () => {
    references = freshDir("smoke-references");
    const [first] = await smoke(options({ scenes: [scene("small", "base")], update: true }));
    expect(first?.wrote).toBe(true);
  });

  it("lists the showcase scenes, each an example script that drives the bridge", () => {
    expect(SCENES.map((entry) => entry.name)).toEqual(["dawn-pond", "river-closeup", "golden-hour-oak", "liquid-lake", "product-still-life", "prop-families", "textile-room", "interior-room", "rainy-valley", "engine-studio"]);
    for (const entry of SCENES) expect(readFileSync(join(defaultOptions().root, entry.script), "utf8")).toContain("Handler(");
  });

  it("passes the same commit again against the stored reference and records the times and the image statistics", async () => {
    const out = freshDir("smoke-again");
    const [result] = await smoke(options({ scenes: [scene("small", "base")], out }));
    expect(result?.passed).toBe(true);
    expect(result?.buildSeconds).toBeGreaterThan(0);
    expect(result?.renderSeconds).toBeGreaterThan(0);
    const record = JSON.parse(readFileSync(join(out, "small", "smoke.json"), "utf8"));
    expect(Object.keys(record.images)).toEqual(["small.png"]);
    expect(record.images["small.png"].grid).toHaveLength(64);
    expect(record.images["small.png"].histogram).toHaveLength(16);
    expect(summaryLine([result!])).toMatch(/^smoke pass 1 scenes/);
  });

  it("fails a scene that throws", async () => {
    const [result] = await smoke(options({ scenes: [scene("small", "throw")] }));
    expect(result?.passed).toBe(false);
    expect(result?.failures[0]).toMatch(/crashed.*delete/);
    expect(summaryLine([result!])).toBe("smoke FAIL small");
  });

  it("fails an all-black frame, and --update refuses to store it", async () => {
    const before = readFileSync(join(references, "small.json"), "utf8");
    const [result] = await smoke(options({ scenes: [scene("small", "black")], update: true }));
    expect(result?.passed).toBe(false);
    expect(result?.wrote).toBe(false);
    expect(result?.failures.some((line) => line.includes("near-black"))).toBe(true);
    expect(readFileSync(join(references, "small.json"), "utf8")).toBe(before);
  });

  it("fails the reference comparison when the sun turns 90 degrees", async () => {
    const [result] = await smoke(options({ scenes: [scene("small", "sun90")] }));
    expect(result?.passed).toBe(false);
    expect(result?.failures.some((line) => line.includes("grid cell changed") || line.includes("histogram distance"))).toBe(true);
  });

  it("fails the reference comparison when the forest is removed", async () => {
    const [result] = await smoke(options({ scenes: [scene("small", "noforest")] }));
    expect(result?.passed).toBe(false);
    expect(result?.failures.some((line) => line.includes("grid cell changed") || line.includes("histogram distance"))).toBe(true);
  });

  it("--update rewrites only the scenes that changed and prints by how much", async () => {
    copyFileSync(join(references, "small.json"), join(references, "moved.json"));
    const old = new Date(2020, 0, 1);
    for (const name of ["small", "moved"]) utimesSync(join(references, `${name}.json`), old, old);
    const unchanged = readFileSync(join(references, "small.json"), "utf8");
    const before = readFileSync(join(references, "moved.json"), "utf8");
    printed.length = 0;
    const results = await smoke(options({ scenes: [scene("small", "base"), scene("moved", "sun90")], update: true }));
    expect(results.map((result) => [result.scene, result.wrote, result.passed])).toEqual([["small", false, true], ["moved", true, true]]);
    expect(readFileSync(join(references, "small.json"), "utf8")).toBe(unchanged);
    expect(statSync(join(references, "small.json")).mtime.getFullYear()).toBe(2020);
    expect(readFileSync(join(references, "moved.json"), "utf8")).not.toBe(before);
    expect(printed.some((line) => /updated moved\/small\.png: max cell colour [\d.]+, max cell luminance [\d.]+, histogram [\d.]+/.test(line))).toBe(true);
    expect(printed.some((line) => line.includes("unchanged small"))).toBe(true);
    rmSync(join(references, "moved.json"));
  });
});
