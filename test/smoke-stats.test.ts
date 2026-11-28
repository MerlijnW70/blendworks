import { describe, expect, it } from "vitest";
import { compareImage, compareScene, sanity, TOLERANCES, type ImageStats } from "../scripts/lib/smoke-stats.js";
import { referenceText } from "../scripts/lib/smoke-scenes.js";

function image(overrides: Partial<ImageStats> = {}): ImageStats {
  const grid = Array.from({ length: 64 }, (_, cell) => [0.2 + (cell % 8) * 0.05, 0.3 + (cell % 4) * 0.05, 0.4] as [number, number, number]);
  const histogram = Array.from({ length: 16 }, (_, bin) => (bin === 4 || bin === 9 ? 0.5 : 0));
  return { size: [320, 180], mean_luminance: 0.45, std_luminance: 0.2, histogram, grid, non_finite: 0, ...overrides };
}

describe("smoke image statistics", () => {
  it("accepts a normal image and refuses NaN or Inf pixels, near-black, near-white and single-colour frames", () => {
    expect(sanity("a.png", image())).toEqual([]);
    expect(sanity("a.png", image({ non_finite: 3 }))[0]).toContain("3 NaN or Inf pixels");
    expect(sanity("a.png", image({ mean_luminance: 0.004, std_luminance: 0.02 }))[0]).toContain("near-black");
    expect(sanity("a.png", image({ mean_luminance: 0.995, std_luminance: 0.02 }))[0]).toContain("near-white");
    expect(sanity("a.png", image({ std_luminance: 0.001 }))[0]).toContain("a single colour");
  });

  it("passes drift inside the tolerances and fails a grid cell, the histogram or the mean beyond them", () => {
    const reference = image();
    const nudged = image({ grid: reference.grid.map((cell) => cell.map((value) => value + TOLERANCES.cellColour / 2) as [number, number, number]) });
    expect(compareImage("a.png", reference, nudged).failures).toEqual([]);
    const cell = image({ grid: reference.grid.map((value, index) => (index === 10 ? ([value[0] + 0.2, value[1], value[2]] as [number, number, number]) : value)) });
    const changed = compareImage("a.png", reference, cell);
    expect(changed.failures.some((line) => line.includes("grid cell changed colour"))).toBe(true);
    expect(changed.cellsOff).toBe(1);
    const moved = compareImage("a.png", reference, image({ histogram: reference.histogram.map((_, bin) => (bin === 2 || bin === 9 ? 0.5 : 0)) }));
    expect(moved.failures.some((line) => line.includes("histogram distance"))).toBe(true);
    const mean = compareImage("a.png", reference, image({ mean_luminance: 0.45 + TOLERANCES.meanLuminance * 2 }));
    expect(mean.failures.some((line) => line.includes("mean luminance"))).toBe(true);
  });

  it("fails when an image is missing, extra or of another size", () => {
    expect(compareScene({ "a.png": image() }, {}).failures[0]).toContain("not rendered");
    expect(compareScene({}, { "a.png": image() }).failures[0]).toContain("not in the reference");
    expect(compareImage("a.png", image(), image({ size: [64, 36] })).failures[0]).toContain("size");
  });

  it("writes a reference as a small JSON file that reads back unchanged", () => {
    const text = referenceText("scene", { "a.png": image() });
    expect(text.length).toBeLessThan(6000);
    expect(JSON.parse(text).images["a.png"]).toEqual(image());
  });
});
