import { writeFileSync } from "node:fs";
import { readScope, type Scope, scopeLines } from "./ci-base.js";
import { collectDurations } from "./durations.js";

export function wallTime(startedIso: string, now: number = Date.now()): string {
  const started = Date.parse(startedIso);
  if (!Number.isFinite(started)) return "unknown";
  const seconds = Math.max(0, Math.round((now - started) / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")} (${seconds} s)`;
}

export function verdict(results: string[], startedIso: string, now: number = Date.now(), scope?: Scope): { passed: boolean; lines: string[] } {
  const bad = results.filter((result) => result !== "success");
  const passed = results.length > 0 && bad.length === 0;
  const lines = [passed ? `all ${results.length} jobs passed` : `FAILED: ${bad.length === 0 ? "no job results" : `${bad.length} of ${results.length} jobs ended ${[...new Set(bad)].join(", ")}`}`];
  lines.push(`total wall time ${wallTime(startedIso, now)}`);
  if (scope !== undefined) lines.push(...scopeLines(scope));
  return { passed, lines };
}

export function ciResultMain(argv: string[] = process.argv.slice(2)): number {
  const [mode, first, second, third] = argv;
  if (mode === "durations" && first !== undefined && second !== undefined) {
    const merged = collectDurations(first);
    writeFileSync(second, `${JSON.stringify(merged, Object.keys(merged).sort(), 2)}\n`);
    console.log(`${Object.keys(merged).length} measured durations merged into ${second}`);
    return 0;
  }
  if (mode === "verdict" && first !== undefined) {
    const { passed, lines } = verdict(first.split(/\s+/).filter((word) => word !== ""), second ?? "", Date.now(), readScope(third));
    for (const line of lines) console.log(line);
    return passed ? 0 : 1;
  }
  console.error("usage: npm run ci:result -- durations <folder> <out> | verdict \"<job results>\" <start time> [<scope json>]");
  return 2;
}
