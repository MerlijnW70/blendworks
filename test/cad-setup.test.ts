import { existsSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { CAD_ENV_VARIABLE, CAD_SETUP_SCRIPT, cadEnvironmentDir, setupCad } from "../src/mcp/install.js";

describe("the CAD environment setup", () => {
  it("puts the environment in the per-user cache beside the Blender slots, or where BLENDWORKS_CAD_ENV says", () => {
    expect(cadEnvironmentDir({ LOCALAPPDATA: join("C:", "Users", "ada", "AppData", "Local") }, "win32", "unused")).toBe(join("C:", "Users", "ada", "AppData", "Local", "blendworks", "cad-env"));
    expect(cadEnvironmentDir({}, "linux", "/home/ada")).toBe(join("/home/ada", ".cache", "blendworks", "cad-env"));
    expect(cadEnvironmentDir({ XDG_CACHE_HOME: "/var/cache/ada" }, "linux", "/home/ada")).toBe(join("/var/cache/ada", "blendworks", "cad-env"));
    expect(cadEnvironmentDir({ XDG_CACHE_HOME: "relative" }, "linux", "/home/ada")).toBe(join("/home/ada", ".cache", "blendworks", "cad-env"));
    expect(cadEnvironmentDir({}, "darwin", "/Users/ada")).toBe(join("/Users/ada", "Library", "Caches", "blendworks", "cad-env"));
    expect(cadEnvironmentDir({ [CAD_ENV_VARIABLE]: "/opt/cad" }, "linux", "/home/ada")).toMatch(/cad$/);
  });

  it("runs the setup script with Blender's Python into the target and reports a failure", () => {
    expect(existsSync(CAD_SETUP_SCRIPT)).toBe(true);
    const calls: string[][] = [];
    const lines: string[] = [];
    const run = (status: number) => setupCad({ python: () => "blender-python", run: (command, args) => (calls.push([command, ...args]), status), log: (line) => lines.push(line), target: "/cache/cad-env" });
    expect(run(0)).toBe(0);
    expect(calls[0]).toEqual(["blender-python", CAD_SETUP_SCRIPT, "/cache/cad-env"]);
    expect(lines.join("\n")).toMatch(/Blender's own Python is not changed/);
    expect(run(3)).toBe(3);
    expect(lines.at(-1)).toMatch(/failed with exit code 3/);
  });
});
