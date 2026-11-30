import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { judge } from "../src/judge/run.js";
import { freshDir } from "./judge/helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { workBudget } from "./setup/work-clock.js";

useBlenderSlot();

type Written = Record<string, { asset: string; spec: string; triangles: number }>;

describe("the engine", workBudget(540_000), () => {
  it("exports the parts of an inline-4 and a V8 to .glb that pass the asset checker: closed, to scale, unwrapped and with materials", async () => {
    const out = freshDir("engine-assets");
    execFileSync(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", "test/fixtures/engine/engine_assets.py", "--", out], {
      env: { ...process.env, BLENDWORKS_DEVICE: "cpu" },
      stdio: "pipe",
    });
    const written = JSON.parse(readFileSync(join(out, "engines.json"), "utf8")) as Written;
    expect(Object.keys(written)).toHaveLength(19);
    const failed: Record<string, string[]> = {};
    for (const [stem, entry] of Object.entries(written)) {
      const report = await judge({ specPath: join(out, entry.spec), assetPath: join(out, entry.asset), outDir: join(out, `judge-${stem}`), preview: true });
      const broken = report.rules.filter((rule) => !rule.pass).map((rule) => `${rule.rule} ${JSON.stringify(rule.measured)}`);
      if (!report.passed) failed[stem] = broken.length > 0 ? broken : [report.summary.slice(0, 400)];
    }
    expect(failed).toEqual({});
  });
});
