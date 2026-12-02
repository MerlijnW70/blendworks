import { execFileSync } from "node:child_process";
import { describe, expect, it } from "vitest";
import { blenderPath } from "../../src/blender.js";
import { useBlenderSlot } from "../setup/slot.js";
import { workBudget } from "../setup/work-clock.js";

useBlenderSlot();

type Judged = { values: { local_contrast: number; detail_energy: number }; failed: string[] };
type Cases = { deterministic: boolean; blades: Judged; flat: Judged; sources: string[]; licences: string[] };

function cases(): Cases {
  const output = execFileSync(blenderPath(), ["--background", "--factory-startup", "--python-exit-code", "1", "--python", "test/look/look_cases.py"], { encoding: "utf8", stdio: "pipe" });
  const line = output.split("\n").find((entry) => entry.startsWith("LOOK_CASES "));
  if (line === undefined) throw new Error("look_cases.py printed no result");
  return JSON.parse(line.slice("LOOK_CASES ".length)) as Cases;
}

describe("the meadow look metrics", workBudget(120_000), () => {
  it("are deterministic, fail a flat render on its contrast and detail, and keep the photos' sources as data", () => {
    const result = cases();
    expect(result.deterministic).toBe(true);
    expect(result.flat.failed).toEqual(expect.arrayContaining(["local_contrast", "detail_energy"]));
    expect(result.flat.values.local_contrast).toBe(0);
    expect(result.blades.values.local_contrast).toBeGreaterThan(result.flat.values.local_contrast);
    expect(result.sources.length).toBeGreaterThanOrEqual(3);
    for (const source of result.sources) expect(source).toMatch(/^https:\/\/commons\.wikimedia\.org\/wiki\/File:/);
    for (const licence of result.licences) expect(licence).toMatch(/^CC/);
  });
});
