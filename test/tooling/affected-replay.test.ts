import { describe, expect, it } from "vitest";
import { failingInLog, introduced, percentile, replayLines, type ReplayRow, scenesInTree } from "../../scripts/lib/affected-replay.js";

const LOG = [
  "shard 2 of 10\tRun this shard\t2026-11-29T17:04:42.9680079Z FAIL [test (8 files)] test/tool-listing-live.test.ts 1.7 s",
  "shard 2 of 10\tRun this shard\t2026-11-29T17:18:15.4599019Z      FAIL test/hung.test.ts worked 0.0 s, past its limit",
  "shard 3 of 10\tRun this shard\t2026-11-29T17:18:15.4599019Z FAIL [test:bridge (20 files)] bridge/tests/test_world_scale.py 12.0 s",
  "smoke scenes 1 of 3\tRender\t2026-11-29T17:30:00.0000000Z FAIL river-closeup build 12.5 s render 3.1 s mean luminance: a.png 0.2",
  "shard 1 of 10\tRun this shard\t2026-11-29T17:04:56.6400537Z FAIL [test (10 files)] test/tooling/guard.test.ts 0.1 s",
].join("\n");

function row(overrides: Partial<ReplayRow>): ReplayRow {
  return { commit: "a".repeat(40), base: "b".repeat(40), subject: "Change", files: 2, packs: ["rocks"], small: true, tests: 120, blender: 3, bridge: 5, scenes: 1, everything: false, failing: [], missed: [], runs: [], ...overrides };
}

describe("the replay of past changes", () => {
  it("reads the failing test files and scenes of a red run from the runner's own lines, not from test output", () => {
    expect(failingInLog(LOG)).toEqual(["bridge/tests/test_world_scale.py", "scene:river-closeup", "test/tool-listing-live.test.ts", "test/tooling/guard.test.ts"]);
  });

  it("counts only the failures a change brought, not those already red at its base", () => {
    expect(introduced(["test/a.test.ts", "test/b.test.ts"], ["test/a.test.ts"])).toEqual(["test/b.test.ts"]);
  });

  it("finds the smoke scenes of a past tree in whichever file listed them then", () => {
    const old = { files: ["scripts/lib/smoke-scenes.ts"], read: () => 'export const SCENES = [\n  { name: "dawn-pond", script: "scenes/dawn_pond.py" },\n];\n' };
    expect(scenesInTree(old)).toEqual([{ name: "dawn-pond", script: "scenes/dawn_pond.py" }]);
  });

  it("reports misses, and the selection sizes of small and big changes apart", () => {
    const rows = [row({}), row({ blender: 7 }), row({ small: false, files: 40, everything: true, failing: ["test/x.test.ts"], missed: ["test/x.test.ts"], runs: [9] })];
    const text = replayLines(rows, "totals").join("\n");
    expect(text).toContain("replay: 3 changes, 1 with known failures, 1 with a failure outside the selection");
    expect(text).toContain("small (one pack, under 10 files): 2 changes; median/p90 selected: Blender vitest 3/7, bridge 5/5, scenes 1/1; everything in 0");
    expect(text).toContain("big: 1 changes");
    expect(text).toContain("MISS aaaaaaa");
    expect(percentile([5, 1, 9, 3], 0.5)).toBe(3);
    expect(percentile([5, 1, 9, 3], 0.9)).toBe(9);
  });
});
