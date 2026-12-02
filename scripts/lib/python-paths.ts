import { posix } from "node:path";

export type SearchRoot = { line: number; expression: string; folder: string | undefined };

const ASSIGNMENT = /^[ \t]*([A-Za-z_]\w*)[ \t]*=[ \t]*(.+?)[ \t]*$/gm;
const INSERT = /sys\.path\.(?:insert\(\s*0\s*,|append\()\s*/g;
const WRAPPERS = ["os.path.abspath", "os.path.realpath", "os.path.normpath", "str"];
const OUTSIDE = "..";
const ANCHOR = "@repo";

function repoFolder(value: string | undefined): string | undefined {
  if (value === undefined) return undefined;
  const path = posix.normalize(value);
  if (path === ANCHOR) return ".";
  if (path.startsWith(`${ANCHOR}/`)) return path.slice(ANCHOR.length + 1);
  return path === OUTSIDE || path.startsWith(`${OUTSIDE}/`) ? OUTSIDE : undefined;
}

export function callArgs(text: string, open: number): { args: string[]; end: number } {
  const args: string[] = [];
  let depth = 0;
  let quote: string | undefined;
  let current = "";
  for (let at = open; at < text.length; at += 1) {
    const char = text[at] as string;
    if (quote !== undefined) {
      current += char;
      if (char === "\\") {
        current += text[at + 1] ?? "";
        at += 1;
      } else if (char === quote) quote = undefined;
      continue;
    }
    if (char === '"' || char === "'") {
      quote = char;
      current += char;
    } else if (char === "(" || char === "[") {
      depth += 1;
      if (depth > 1) current += char;
    } else if (char === ")" || char === "]") {
      depth -= 1;
      if (depth === 0) return { args: [...args, current.trim()].filter((arg) => arg !== ""), end: at + 1 };
      current += char;
    } else if (char === "," && depth === 1) {
      args.push(current.trim());
      current = "";
    } else if (depth >= 1) current += char;
  }
  return { args, end: text.length };
}

function call(expression: string, name: string): string[] | undefined {
  if (!expression.startsWith(`${name}(`)) return undefined;
  const { args, end } = callArgs(expression, name.length);
  return end === expression.length ? args : undefined;
}

export function evaluate(expression: string, file: string, names: Map<string, string>, seen: Set<string> = new Set()): string | undefined {
  const text = expression.trim();
  if (text === "__file__") return file;
  const literal = /^(["'])([^"'\\]*)\1$/.exec(text);
  if (literal !== null) return literal[2];
  if (/^[A-Za-z_]\w*$/.test(text)) {
    const value = names.get(text);
    if (value === undefined || seen.has(text)) return undefined;
    return evaluate(value, file, names, new Set([...seen, text]));
  }
  for (const wrapper of WRAPPERS) {
    const args = call(text, wrapper);
    if (args?.length === 1) return evaluate(args[0] ?? "", file, names, seen);
  }
  const parent = call(text, "os.path.dirname");
  if (parent?.length === 1) {
    const inner = evaluate(parent[0] ?? "", file, names, seen);
    return inner === undefined ? undefined : posix.dirname(inner);
  }
  const joined = call(text, "os.path.join");
  if (joined !== undefined && joined.length > 0) {
    const parts = joined.map((arg) => evaluate(arg, file, names, seen));
    return parts.every((part): part is string => part !== undefined) ? posix.normalize(posix.join(...parts)) : undefined;
  }
  return undefined;
}

export function assignments(text: string): Map<string, string> {
  const names = new Map<string, string>();
  for (const match of text.matchAll(ASSIGNMENT)) if (!names.has(match[1] ?? "")) names.set(match[1] ?? "", match[2] ?? "");
  return names;
}

export function anchoredPaths(file: string, text: string): string[] {
  const names = assignments(text);
  const found = new Set<string>();
  for (const match of text.matchAll(/os\.path\.join\(/g)) {
    const start = match.index ?? 0;
    const { end } = callArgs(text, start + match[0].length - 1);
    const path = repoFolder(evaluate(text.slice(start, end), `${ANCHOR}/${file}`, names));
    if (path !== undefined && path !== OUTSIDE && path !== ".") found.add(path);
  }
  return [...found];
}

export function searchRootsOf(file: string, text: string): SearchRoot[] {
  const names = assignments(text);
  const roots: SearchRoot[] = [];
  for (const match of text.matchAll(INSERT)) {
    const start = (match.index ?? 0) + match[0].length;
    const { args } = callArgs(`(${text.slice(start)}`, 0);
    const expression = args[0] ?? "";
    roots.push({ line: text.slice(0, match.index ?? 0).split("\n").length, expression, folder: repoFolder(evaluate(expression, `${ANCHOR}/${file}`, names)) });
  }
  return roots;
}
