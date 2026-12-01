export type StageCounts = { objects: number; instances: number; triangles: number };

export type StageRecord = StageCounts & {
  stage: string;
  wall_seconds: number;
  cpu_seconds: number;
  peak_memory_mb: number;
  memory_rise_mb: number;
  added: StageCounts;
  commands: number;
};

export type Telemetry = {
  stages: StageRecord[];
  totals: StageCounts & { wall_seconds: number; cpu_seconds: number; peak_memory_mb: number };
  commands: { command: string; stage: string; calls: number; wall_seconds: number; cpu_seconds: number }[];
  counting_seconds: number;
};

const HEADERS = ["stage", "wall s", "cpu s", "peak MiB", "rise MiB", "objects", "instances", "triangles"];

function cells(record: StageRecord): string[] {
  return [record.stage, record.wall_seconds.toFixed(1), record.cpu_seconds.toFixed(1), record.peak_memory_mb.toFixed(0), record.memory_rise_mb.toFixed(0), String(record.objects), String(record.instances), String(record.triangles)];
}

export function stageTable(telemetry: Telemetry): string[] {
  const rows = [HEADERS, ...telemetry.stages.map(cells)];
  const widths = HEADERS.map((_, column) => Math.max(...rows.map((row) => (row[column] as string).length)));
  return rows.map((row) => row.map((cell, column) => (column === 0 ? cell.padEnd(widths[column] as number) : cell.padStart(widths[column] as number))).join("  "));
}

export function isTelemetryFile(name: string): boolean {
  return name === "telemetry.json" || name.endsWith(".telemetry.json");
}
