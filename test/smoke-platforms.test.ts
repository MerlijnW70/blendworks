import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { compareScene, TOLERANCES, type Comparison, type ImageStats } from "../scripts/lib/smoke-stats.js";

type Scenes = Record<string, Record<string, ImageStats>>;
type Cell = [number, number, number];

const references = join(import.meta.dirname, "..", "scripts", "smoke-references");
const platforms = JSON.parse(readFileSync(join(import.meta.dirname, "fixtures", "smoke-platforms", "renders.json"), "utf8")) as Record<string, Scenes>;
const SCENES = ["dawn-pond", "river-closeup", "golden-hour-oak", "liquid-lake", "product-still-life", "interior-room"];
const BOTH_RUNNER_CPUS = ["interior-room"];
const HEADROOM = 2;

function reference(scene: string): Record<string, ImageStats> {
  return (JSON.parse(readFileSync(join(references, `${scene}.json`), "utf8")) as { images: Record<string, ImageStats> }).images;
}

function mapImages(images: Record<string, ImageStats>, change: (image: ImageStats) => ImageStats): Record<string, ImageStats> {
  return Object.fromEntries(Object.entries(images).map(([name, image]) => [name, change(image)]));
}

const REGRESSIONS: Record<string, { size: string; expect: string; change: (image: ImageStats) => ImageStats }> = {
  exposure: {
    size: "every pixel 5 % brighter",
    expect: "mean luminance",
    change: (image) => ({ ...image, mean_luminance: image.mean_luminance * 1.05, grid: image.grid.map((cell) => cell.map((value) => value * 1.05) as Cell) }),
  },
  object: {
    size: "one 40 x 22 px cell 0.1 greener",
    expect: "grid cell changed colour",
    change: (image) => ({ ...image, grid: image.grid.map((cell, index) => (index === 27 ? [cell[0], cell[1] + 0.1, cell[2]] : cell) as Cell) }),
  },
  tones: {
    size: "7 % of the pixels one histogram bin brighter",
    expect: "histogram distance",
    change: (image) => {
      const histogram = [...image.histogram];
      const bin = Math.min(histogram.indexOf(Math.max(...histogram)), histogram.length - 2);
      histogram[bin] = (histogram[bin] as number) - 0.07;
      histogram[bin + 1] = (histogram[bin + 1] as number) + 0.07;
      return { ...image, histogram };
    },
  },
};

describe("smoke references across platforms", () => {
  const rows = Object.entries(platforms).flatMap(([platform, scenes]) => Object.entries(scenes).map(([scene, images]) => ({ platform, scene, images })));

  it("holds renders from Windows, a Linux desktop and the GitHub runner on AMD and Intel (every scene)", () => {
    expect(Object.keys(platforms)).toEqual(["windows-cpu", "linux-github-runner", "linux-wsl", "linux-github-runner-intel"]);
    expect(Object.keys(platforms["linux-github-runner"] as Scenes)).toEqual(SCENES);
    expect(Object.keys(platforms["linux-github-runner-intel"] as Scenes)).toEqual(BOTH_RUNNER_CPUS);
  });

  it.each(rows)("accepts the $platform render of $scene against the committed reference", ({ scene, images }) => {
    expect(compareScene(reference(scene), images).failures).toEqual([]);
  });

  it("keeps the tolerances at least twice the largest measured difference between platforms", () => {
    const worst = { cellColour: 0, cellLuminance: 0, histogram: 0, meanLuminance: 0 };
    const keys = Object.keys(worst) as (keyof typeof worst)[];
    for (const { scene, images } of rows) {
      for (const comparison of Object.values(compareScene(reference(scene), images).images) as Comparison[]) {
        for (const key of keys) worst[key] = Math.max(worst[key], comparison[key]);
      }
    }
    for (const key of keys) expect(TOLERANCES[key], key).toBeGreaterThanOrEqual(HEADROOM * worst[key]);
  });

  describe.each(Object.entries(REGRESSIONS))("a regression of %s", (_name, regression) => {
    it.each(rows)("fails on the $platform render of $scene and passes without it", ({ scene, images }) => {
      const injected = compareScene(reference(scene), mapImages(images, regression.change));
      expect(injected.failures.some((line) => line.includes(regression.expect)), `${regression.size}: ${injected.failures.join("; ")}`).toBe(true);
      expect(compareScene(reference(scene), images).failures).toEqual([]);
    });
  });
});
