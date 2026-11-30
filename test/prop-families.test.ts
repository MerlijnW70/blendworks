import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../src/blender.js";
import { judge } from "../src/judge/run.js";
import { freshDir } from "./judge/helpers.js";
import { useBlenderSlot } from "./setup/slot.js";
import { workBudget } from "./setup/work-clock.js";
import { statedLimitMs } from "../scripts/lib/file-limits.js";

useBlenderSlot();

type Written = Record<string, { asset: string; spec: string; parts: number; triangles: number }>;

describe("the prop families", workBudget(statedLimitMs("test/prop-families.test.ts")), () => {
  it("export every family to .glb that passes the asset checker against the spec the family generates", async () => {
    const out = freshDir("prop-families");
    execFileSync(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", "test/fixtures/props/prop_assets.py", "--", out, "1"], {
      env: { ...process.env, BLENDWORKS_DEVICE: "cpu" },
      stdio: "pipe",
    });
    const written = JSON.parse(readFileSync(join(out, "props.json"), "utf8")) as Written;
    expect(Object.keys(written)).toHaveLength(11);
    const failed: Record<string, string[]> = {};
    for (const [kind, entry] of Object.entries(written)) {
      const report = await judge({ specPath: join(out, entry.spec), assetPath: join(out, entry.asset), outDir: join(out, `judge-${entry.spec.split(".")[0]}`), preview: true });
      const broken = report.rules.filter((rule) => !rule.pass).map((rule) => `${rule.rule} ${JSON.stringify(rule.measured)}`);
      if (!report.passed) failed[kind] = broken.length > 0 ? broken : [report.summary.slice(0, 400)];
      const triangles = report.measurements?.triangles ?? 0;
      expect(Math.abs(triangles - entry.triangles), kind).toBeLessThanOrEqual(entry.triangles * 0.001);
    }
    expect(failed).toEqual({});
  });
});
