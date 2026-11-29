import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { BALANCE_RATIO } from "../../scripts/lib/shard.js";
import { parseYaml, type Yaml } from "../../scripts/lib/mini-yaml.js";
import { SCENES, type Scene, type SceneResult } from "../../scripts/lib/smoke-scenes.js";
import { medianSeconds, plannedSeconds, refreshSmokeDurations, sceneSeconds, sceneShard, sceneShards, SHARD_LIMIT_SECONDS, smokeDurations } from "../../scripts/lib/smoke-shards.js";

const REPO = resolve(import.meta.dirname, "../..");
const DURATIONS = smokeDurations();
const made: string[] = [];

function names(shards: Scene[][]): string[][] {
  return shards.map((shard) => shard.map((scene) => scene.name));
}

function folder(): string {
  const path = mkdtempSync(join(tmpdir(), "blendworks-smoke-shards-"));
  made.push(path);
  return path;
}

function asObject(value: Yaml | undefined): Record<string, Yaml> {
  return value !== undefined && typeof value === "object" && !Array.isArray(value) ? value : {};
}

afterEach(() => {
  for (const path of made.splice(0)) rmSync(path, { recursive: true, force: true });
});

describe("the smoke scenes are split into shards by measured duration", () => {
  it("measures every scene, and no scene that is gone", () => {
    expect(Object.keys(DURATIONS).sort()).toEqual(SCENES.map((scene) => scene.name).sort());
    for (const seconds of Object.values(DURATIONS)) expect(seconds).toBeGreaterThan(0);
  });

  it("puts every scene in exactly one shard, for any shard count from 1 to 10", () => {
    for (let count = 1; count <= 10; count += 1) {
      const shards = names(sceneShards(SCENES, DURATIONS, count));
      expect(shards.length).toBe(count);
      expect(shards.flat().sort(), `N=${count}`).toEqual(SCENES.map((scene) => scene.name).sort());
    }
  });

  it("splits the same way every time and whatever order the scenes are listed in", () => {
    for (let count = 1; count <= 10; count += 1) {
      const first = names(sceneShards(SCENES, DURATIONS, count));
      expect(names(sceneShards(SCENES, DURATIONS, count))).toEqual(first);
      const reversed = names(sceneShards([...SCENES].reverse(), DURATIONS, count));
      expect(reversed.map((shard) => [...shard].sort())).toEqual(first.map((shard) => [...shard].sort()));
    }
  });

  it(`keeps every shard within ${BALANCE_RATIO.toFixed(2)} times the mean load, or at the longest scene when one scene is longer`, () => {
    const longest = Math.max(...Object.values(DURATIONS));
    for (let count = 1; count <= 10; count += 1) {
      const loads = sceneShards(SCENES, DURATIONS, count).map((shard) => plannedSeconds(shard, SCENES, DURATIONS));
      const mean = loads.reduce((sum, load) => sum + load, 0) / count;
      expect(Math.max(...loads), `N=${count}`).toBeLessThanOrEqual(Math.max(mean * BALANCE_RATIO, longest) + 1e-6);
    }
  });

  it("gives a new scene with no measured time the median time and still runs it once", () => {
    const added: Scene[] = [...SCENES, { name: "brand-new", script: "docs/examples/brand_new.py" }];
    const median = medianSeconds(added, DURATIONS);
    const known = SCENES.map((scene) => DURATIONS[scene.name] as number).sort((a, b) => a - b);
    expect(known).toContain(median);
    for (let count = 1; count <= 10; count += 1) {
      const shards = sceneShards(added, DURATIONS, count);
      expect(names(shards).flat().sort(), `N=${count}`).toEqual(added.map((scene) => scene.name).sort());
      const home = shards.find((shard) => shard.some((scene) => scene.name === "brand-new")) ?? [];
      const others = home.filter((scene) => scene.name !== "brand-new");
      expect(plannedSeconds(home, added, DURATIONS)).toBeCloseTo(others.reduce((sum, scene) => sum + (DURATIONS[scene.name] as number), 0) + median, 6);
    }
  });

  it("runs the scenes of one shard in the order the scenes are listed", () => {
    const mine = sceneShard(SCENES, DURATIONS, { index: 1, count: 3 });
    expect(mine.map((scene) => SCENES.indexOf(scene))).toEqual(mine.map((scene) => SCENES.indexOf(scene)).sort((a, b) => a - b));
    expect(sceneShard(SCENES, DURATIONS, { index: 1, count: 1 })).toEqual(SCENES);
  });
});

describe("the measured times follow the CI runs", () => {
  it("records the build and render seconds of the scenes that passed", () => {
    const result = (scene: string, passed: boolean): SceneResult => ({ scene, passed, buildSeconds: 100.04, renderSeconds: 20.02, failures: [], changes: [], wrote: false, images: {} });
    expect(sceneSeconds([result("a", true), result("b", false)])).toEqual({ a: 120.1 });
  });

  it("refreshes the committed times from the durations of the CI shards, keeping a scene that was not measured", () => {
    const root = folder();
    const shard = join(root, "logs-smoke-1");
    mkdirSync(shard);
    writeFileSync(join(shard, "durations.json"), JSON.stringify({ "dawn-pond": 500.5, "test/x.test.ts": 3 }));
    const path = join(root, "smoke-durations.json");
    writeFileSync(path, JSON.stringify({ "dawn-pond": 1, "liquid-lake": 900, gone: 5 }));
    const kept = refreshSmokeDurations(root, SCENES, path);
    expect(kept.written).toEqual({ "dawn-pond": 500.5, "liquid-lake": 900 });
    expect(kept.missing.length).toBe(SCENES.length - 2);
    expect(JSON.parse(readFileSync(path, "utf8"))).toEqual(kept.written);
  });
});

describe("the workflow runs the smoke scenes as a matrix of shards", () => {
  const text = readFileSync(join(REPO, ".github", "workflows", "check.yml"), "utf8");
  const jobs = asObject(asObject(parseYaml(text))["jobs"]);
  const smoke = asObject(jobs["smoke"]);
  const shards = JSON.parse(String(asObject(asObject(smoke["strategy"])["matrix"])["shard"])) as number[];
  const steps = (Array.isArray(smoke["steps"]) ? smoke["steps"] : []) as unknown as { run?: string; uses?: string; with?: Record<string, string> }[];

  it("lists the shards 1 to N, never stops the others when one fails, and names each", () => {
    expect(shards.length).toBeGreaterThanOrEqual(2);
    expect(shards).toEqual(shards.map((_, at) => at + 1));
    expect(asObject(smoke["strategy"])["fail-fast"]).toBe("false");
    expect(String(smoke["name"])).toContain(`\${{ matrix.shard }} of ${shards.length}`);
  });

  it("starts each shard with its own index and the matrix size", () => {
    const run = steps.find((step) => step.run?.includes("npm run smoke:scenes") === true)?.run ?? "";
    expect(run).toContain(`npm run smoke:scenes -- --shard \${{ matrix.shard }}/${shards.length}`);
  });

  it("expects no shard over the limit with the measured times, and leaves room in the job timeout", () => {
    const loads = sceneShards(SCENES, DURATIONS, shards.length).map((shard) => plannedSeconds(shard, SCENES, DURATIONS));
    expect(Math.max(...loads)).toBeLessThanOrEqual(SHARD_LIMIT_SECONDS);
    expect(Number(smoke["timeout-minutes"]) * 60).toBeGreaterThan(Math.max(...loads) * 1.5);
    expect(Number(smoke["timeout-minutes"])).toBeLessThanOrEqual(60);
  });

  it("uploads the durations and, on a failure, the comparison images, once per shard", () => {
    const uploads = steps.filter((step) => step.uses?.startsWith("actions/upload-artifact@") === true);
    expect(uploads.map((step) => step.with?.["name"])).toEqual(["logs-smoke-${{ matrix.shard }}", "smoke-images-${{ matrix.shard }}"]);
  });

  it("is waited for by the result job", () => {
    expect(String(asObject(jobs["result"])["needs"])).toContain("smoke");
  });
});
