import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { SEGMENT_ENV_VARIABLE, SEGMENT_MODELS, SEGMENT_SETUP_SCRIPT, segmentEnvironmentDir, setupSegment } from "../src/mcp/install.js";

type ModelFile = { path: string; bytes: number; sha256: string };
type Model = { repo: string; revision: string; licence: string; licence_url: string; upstream: string; files: ModelFile[] };

describe("the segmentation environment setup", () => {
  it("puts the environment beside the CAD environment in the per-user cache, or where BLENDWORKS_SEGMENT_ENV says", () => {
    expect(segmentEnvironmentDir({ LOCALAPPDATA: join("C:", "Users", "ada", "AppData", "Local") }, "win32", "unused")).toBe(join("C:", "Users", "ada", "AppData", "Local", "blendworks", "segment-env"));
    expect(segmentEnvironmentDir({}, "linux", "/home/ada")).toBe(join("/home/ada", ".cache", "blendworks", "segment-env"));
    expect(segmentEnvironmentDir({}, "darwin", "/Users/ada")).toBe(join("/Users/ada", "Library", "Caches", "blendworks", "segment-env"));
    expect(segmentEnvironmentDir({ BLENDWORKS_CAD_ENV: "/opt/cad" }, "linux", "/home/ada")).toBe(join("/home/ada", ".cache", "blendworks", "segment-env"));
    expect(segmentEnvironmentDir({ [SEGMENT_ENV_VARIABLE]: "/opt/segment" }, "linux", "/home/ada")).toMatch(/segment$/);
  });

  it("runs the setup script with Blender's Python, the target and the pinned model list, and reports a failure", () => {
    expect(existsSync(SEGMENT_SETUP_SCRIPT)).toBe(true);
    const calls: string[][] = [];
    const lines: string[] = [];
    const run = (status: number) => setupSegment({ python: () => "blender-python", run: (command, args) => (calls.push([command, ...args]), status), log: (line) => lines.push(line), target: "/cache/segment-env" });
    expect(run(0)).toBe(0);
    expect(calls[0]).toEqual(["blender-python", SEGMENT_SETUP_SCRIPT, "/cache/segment-env", SEGMENT_MODELS]);
    expect(lines.join("\n")).toMatch(/Blender's own Python is not changed/);
    expect(run(2)).toBe(2);
    expect(lines.at(-1)).toMatch(/failed with exit code 2/);
  });

  it("pins every model to a commit and every file to its size and sha256, with an open licence and its source", () => {
    const models = JSON.parse(readFileSync(SEGMENT_MODELS, "utf8")) as Record<string, Model>;
    expect(Object.keys(models).sort()).toEqual(["birefnet", "sam2"]);
    for (const model of Object.values(models)) {
      expect(model.revision).toMatch(/^[0-9a-f]{40}$/);
      expect(["MIT", "Apache-2.0"]).toContain(model.licence);
      expect(model.licence_url).toMatch(/^https:\/\//);
      expect(model.upstream).toMatch(/^https:\/\//);
      for (const file of model.files) {
        expect(file.sha256).toMatch(/^[0-9a-f]{64}$/);
        expect(file.bytes).toBeGreaterThan(0);
        expect(file.path).toMatch(/^onnx\//);
      }
    }
  });
});
