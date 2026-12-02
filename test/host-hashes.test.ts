import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { freshDir } from "./judge/helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const ARTIFACTS = ["eroded-heightfield", "tree-skeleton", "cover-layout", "character"];
const PLATFORMS = ["windows", "linux-wsl", "linux-github-runner"];
const recorded = JSON.parse(readFileSync(join(import.meta.dirname, "fixtures", "smoke-platforms", "hashes.json"), "utf8")) as Record<string, Record<string, string>>;

describe("artifacts that must match on every host", workBudget(900_000), () => {
  it("hold one hash per artifact, recorded on Windows, a Linux desktop and the GitHub runner", () => {
    expect(Object.keys(recorded)).toEqual(PLATFORMS);
    for (const artifact of ARTIFACTS) expect(new Set(PLATFORMS.map((platform) => recorded[platform]?.[artifact])).size, artifact).toBe(1);
  });

  it("build here to the recorded hashes", () => {
    const out = freshDir("host-hashes");
    execFileSync(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", "test/host_hashes.py", "--", out, ARTIFACTS.join(",")], { env: { ...process.env, BLENDWORKS_DEVICE: "cpu" }, stdio: "pipe" });
    expect(JSON.parse(readFileSync(join(out, "hashes.json"), "utf8"))).toEqual(recorded[PLATFORMS[0] as string]);
  });
});
