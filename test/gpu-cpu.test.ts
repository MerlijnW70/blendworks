import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { freshDir } from "./judge/helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { workBudget } from "./setup/work-clock.js";

useBlenderSlot();

type Scene = { gpu_against_cpu: number; seed_noise: number };
type Result = { gpu: boolean; reason: string | null; scenes: Record<string, Scene> };

describe("GPU against CPU renders", workBudget(600_000), () => {
  it("differ from the CPU render of a product, an interior and a landscape by no more than the CPU's own seed-to-seed noise", (context) => {
    const out = freshDir("gpu-cpu");
    execFileSync(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", "test/gpu_cpu_renders.py", "--", out], { env: { ...process.env, BLENDWORKS_DEVICE: "auto" }, stdio: "pipe" });
    const result = JSON.parse(readFileSync(join(out, "gpu-cpu.json"), "utf8")) as Result;
    if (!result.gpu) {
      console.log(`skipped: no usable GPU here (${result.reason ?? "unknown"})`);
      context.skip();
      return;
    }
    console.log(JSON.stringify(result.scenes));
    expect(Object.keys(result.scenes)).toEqual(["product", "interior", "landscape"]);
    for (const [scene, { gpu_against_cpu, seed_noise }] of Object.entries(result.scenes)) expect(gpu_against_cpu, scene).toBeLessThanOrEqual(seed_noise);
  });
});
