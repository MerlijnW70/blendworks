import { describe, expect, it } from "vitest";
import { isTelemetryFile, stageTable, type StageRecord, type Telemetry } from "../scripts/lib/smoke-telemetry.js";

function stage(name: string, wall: number): StageRecord {
  return { stage: name, wall_seconds: wall, cpu_seconds: 2 * wall, peak_memory_mb: 1234.4, memory_rise_mb: 10, objects: 3, instances: 40, triangles: 120000, added: { objects: 1, instances: 0, triangles: 12 }, commands: 2 };
}

const TELEMETRY: Telemetry = {
  stages: [stage("terrain", 13.94), stage("render", 6.5)],
  totals: { wall_seconds: 20.44, cpu_seconds: 40.88, peak_memory_mb: 1234.4, objects: 3, instances: 40, triangles: 120000 },
  commands: [{ command: "heightfield", stage: "terrain", calls: 1, wall_seconds: 13.94, cpu_seconds: 27.88 }],
  counting_seconds: 0.1,
};

describe("smoke stage telemetry", () => {
  it("prints one aligned row per stage with time, memory and scene size", () => {
    const lines = stageTable(TELEMETRY);
    expect(lines).toHaveLength(3);
    expect(lines[0]?.split(/\s+/)).toEqual(["stage", "wall", "s", "cpu", "s", "peak", "MiB", "rise", "MiB", "objects", "instances", "triangles"]);
    expect(lines[1]?.split(/\s+/)).toEqual(["terrain", "13.9", "27.9", "1234", "10", "3", "40", "120000"]);
    expect(new Set(lines.map((line) => line.length)).size).toBe(1);
  });

  it("keeps the telemetry files of a scene folder", () => {
    expect(isTelemetryFile("telemetry.json")).toBe(true);
    expect(isTelemetryFile("dawn-pond.telemetry.json")).toBe(true);
    expect(isTelemetryFile("dawn-pond.exr")).toBe(false);
  });
});
