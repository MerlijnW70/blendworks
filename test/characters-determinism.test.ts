import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { freshDir } from "./judge/helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { workBudget } from "./setup/work-clock.js";

useBlenderSlot();

const ASSETS = ["hero", "fox", "chest"];

function build(name: string): Record<string, string> {
  const out = freshDir(name);
  const env = { ...process.env, BLENDWORKS_CHARACTER_SHOTS: "0", BLENDWORKS_DEVICE: "cpu" };
  execFileSync(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", "scenes/characters.py", "--", out], { env, stdio: "pipe" });
  return Object.fromEntries(ASSETS.map((asset) => [asset, createHash("sha256").update(readFileSync(join(out, `${asset}.glb`))).digest("hex")]));
}

describe("character exports", workBudget(600_000), () => {
  it("are byte-identical when two fresh Blender processes build the same characters", () => {
    const first = build("characters-first");
    const second = build("characters-second");
    expect(second).toEqual(first);
  });
});
