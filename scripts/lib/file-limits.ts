export const FILE_LIMIT_VARIABLE = "BLENDWORKS_FILE_LIMIT_S";
export const HEARTBEAT_VARIABLE = "BLENDWORKS_HEARTBEAT_S";

export const DEFAULT_FILE_LIMIT_S = 600;
export const DEFAULT_HEARTBEAT_S = 60;

export const EXEMPT_FILES: Record<string, string> = {
  "test/judge/equivalence.test.ts": "it judges every stored fixture, so its work grows with the fixture count; each judge run has its own work budget (CASE_WORK_MS), which stops a hung run within five minutes",
};

export const STATED_LIMITS_S: Record<string, { seconds: number; reason: string }> = {
  "test/prop-families.test.ts": { seconds: 1200, reason: "exports and checks 11 prop families; about 850 s on CI runners" },
};

export function statedLimitMs(file: string): number {
  const stated = STATED_LIMITS_S[file];
  if (stated === undefined) throw new Error(`${file} has no stated limit in STATED_LIMITS_S`);
  return stated.seconds * 1000;
}

function seconds(name: string, fallback: number, env: NodeJS.ProcessEnv): number {
  const value = Number(env[name]);
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

export function fileLimitMs(env: NodeJS.ProcessEnv = process.env): number {
  return seconds(FILE_LIMIT_VARIABLE, DEFAULT_FILE_LIMIT_S, env) * 1000;
}

export function heartbeatMs(env: NodeJS.ProcessEnv = process.env): number {
  return seconds(HEARTBEAT_VARIABLE, DEFAULT_HEARTBEAT_S, env) * 1000;
}

export function isExempt(file: string, exempt: Record<string, string> = EXEMPT_FILES): boolean {
  return Object.hasOwn(exempt, file);
}
