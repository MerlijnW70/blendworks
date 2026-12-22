import { formatArgs, stripGuardFields } from "./routing/format.js";
import { SEARCH_TOOL } from "./routing/names.js";

export const SCHEMA_ECHO_CHARS = 1200;
export const PROBLEMS_SHOWN = 10;
export const SUBSCHEMA_HINTS_SHOWN = 3;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function editDistance(a: string, b: string): number {
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i += 1) {
    const next = [i];
    for (let j = 1; j <= b.length; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      next[j] = Math.min(prev[j]! + 1, next[j - 1]! + 1, prev[j - 1]! + cost);
    }
    prev = next;
  }
  return prev[b.length]!;
}

function keyScore(unknown: string, candidate: string): number {
  const u = unknown.toLowerCase();
  const k = candidate.toLowerCase();
  if (u === k) return 0;
  if (u.length >= 3 && k.length >= 3) {
    if (k.startsWith(u) || u.startsWith(k)) return 1;
    if (k.includes(u) || u.includes(k)) return 2;
  }
  const distance = editDistance(u, k);
  const limit = Math.min(2, Math.floor(Math.max(u.length, k.length) / 3));
  return distance <= limit ? 2 + distance : Infinity;
}

function closestKey(unknown: string, keys: string[]): string | undefined {
  let best: string | undefined;
  let bestScore = Infinity;
  for (const key of keys) {
    const score = keyScore(unknown, key);
    if (score < bestScore) {
      best = key;
      bestScore = score;
    }
  }
  return best;
}

function annotateProblem(problem: string, keys: string[]): string {
  if (keys.length === 0) return problem;
  const match = /Unrecognized keys?: (.+)/.exec(problem);
  if (match === null) return problem;
  const hints: string[] = [];
  for (const entry of match[1]!.matchAll(/"([^"]+)"/g)) {
    const suggestion = closestKey(entry[1]!, keys);
    if (suggestion !== undefined && !hints.includes(suggestion)) hints.push(suggestion);
  }
  return hints.length === 0 ? problem : `${problem} (did you mean ${hints.join(", ")}?)`;
}

function problemPath(problem: string): string | undefined {
  const colon = problem.indexOf(": ");
  if (colon < 0) return undefined;
  const prefix = problem.slice(0, colon);
  return prefix === "arguments" ? undefined : prefix;
}

function resolveSubSchema(root: Record<string, unknown>, path: string): Record<string, unknown> | undefined {
  let current: Record<string, unknown> = root;
  for (const segment of path.split(".")) {
    let next: unknown;
    const props = current["properties"];
    if (isRecord(props) && Object.hasOwn(props, segment)) {
      next = props[segment];
    } else if (isRecord(current["items"])) {
      const items = current["items"];
      const itemProps = items["properties"];
      if (/^\d+$/.test(segment)) next = items;
      else if (isRecord(itemProps) && Object.hasOwn(itemProps, segment)) next = itemProps[segment];
    }
    if (!isRecord(next)) return undefined;
    current = next;
  }
  return current;
}

export function badArguments(name: string, problems: string[], schema: unknown): string {
  const stripped = isRecord(schema) ? stripGuardFields(schema) : undefined;
  const rootKeys = stripped !== undefined && isRecord(stripped["properties"]) ? Object.keys(stripped["properties"]) : [];
  const nested = new Map<string, Record<string, unknown>>();
  const listed = problems
    .slice(0, PROBLEMS_SHOWN)
    .map((problem) => {
      const path = problemPath(problem);
      const sub = stripped !== undefined && path !== undefined ? resolveSubSchema(stripped, path) : undefined;
      const subProps = sub !== undefined && isRecord(sub["properties"]) ? sub["properties"] : undefined;
      if (path !== undefined && sub !== undefined && subProps !== undefined && nested.size < SUBSCHEMA_HINTS_SHOWN && !nested.has(path)) {
        nested.set(path, sub);
      }
      return annotateProblem(problem, subProps !== undefined ? Object.keys(subProps) : rootKeys);
    })
    .join("; ");
  const more = problems.length > PROBLEMS_SHOWN ? `; and ${problems.length - PROBLEMS_SHOWN} more` : "";
  const echo = JSON.stringify(stripped ?? schema);
  const suffix =
    stripped !== undefined && echo.length > SCHEMA_ECHO_CHARS
      ? `${nested.size > 0 ? [...nested.entries()].map(([path, sub]) => `${path} Args: ${formatArgs(sub)}`).join("; ") : `Args: ${formatArgs(stripped)}`} (call ${SEARCH_TOOL} with names: ["${name}"] for the full schema)`
      : `Its schema: ${echo}`;
  return `bad_args: ${name} refused these arguments: ${listed}${more}. ${suffix}`;
}

export const START_HINT =
  "Set BLENDER to the full path of a working Blender (npm run doctor shows what is found), then call again: the server tries to start it again on the next call. If that does not help, restart the MCP server.";
