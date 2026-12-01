import { pythonResolver, type Source } from "./dep-graph.js";
import { moduleScope, pythonShape } from "./python-shape.js";

export const MODULE_LEVEL = "<module>";
export const WHOLE_MODULE = "*";

export type SymbolIndex = { referrers: Map<string, Set<string>>; definitions: Set<string> };

export type SymbolReach = { symbols: Set<string>; files: Map<string, string>; moduleLevel: Map<string, string> };

const ASSIGNED = /^([A-Za-z_]\w*)\s*(?::[^=\n]*)?=(?!=)/;
const IMPORT_START =/^\s*(?:from\s+\S+\s+)?import\s/;
const DOCSTRING = /^(\s*)("""|''')[\s\S]*?\2/gm;
const COMMENT = /#[^\n]*/g;
const REFERENCE = /(?<![\w.])([A-Za-z_]\w*)(?:\s*\.\s*([A-Za-z_]\w*))?/g;

export function symbolKey(file: string, symbol: string): string {
  return `${file}:${symbol}`;
}

function splitKey(key: string): [string, string] {
  const at = key.lastIndexOf(":");
  return [key.slice(0, at), key.slice(at + 1)];
}

function blank(text: string): string {
  return text.replace(DOCSTRING, (match) => match.replace(/[^\n]/g, " ")).replace(COMMENT, (match) => " ".repeat(match.length));
}

function importLines(lines: string[]): Set<number> {
  const out = new Set<number>();
  let open = false;
  lines.forEach((line, index) => {
    if (open || IMPORT_START.test(line)) {
      out.add(index);
      open = (open || line.includes("(")) && !line.includes(")");
    }
  });
  return out;
}

function assignmentTargets(lines: string[]): (string | undefined)[] {
  let current: string | undefined;
  return lines.map((line) => {
    if (line.trim() !== "" && !/^\s/.test(line)) current = ASSIGNED.exec(line)?.[1];
    return current;
  });
}

export function symbolIndex(source: Source): SymbolIndex {
  const resolve = pythonResolver(source.files);
  const referrers = new Map<string, Set<string>>();
  const definitions = new Set<string>();
  const refer = (target: string, from: string): void => {
    if (target !== from) referrers.set(target, (referrers.get(target) ?? new Set()).add(from));
  };
  for (const file of source.files.filter((name) => name.endsWith(".py"))) {
    const text = source.read(file) ?? "";
    const shape = pythonShape(text);
    const scope = moduleScope(file, text, resolve);
    for (const [alias, [module, name]] of scope.names) refer(symbolKey(module, name), symbolKey(file, alias));
    const lines = blank(text).split("\n");
    const targets = assignmentTargets(lines);
    for (const fn of shape.functions) definitions.add(symbolKey(file, fn.inClass ?? fn.name));
    const top = new Set([...shape.functions.map((fn) => fn.inClass ?? fn.name), ...targets.filter((target): target is string => target !== undefined)]);
    const imports = importLines(lines);
    lines.forEach((line, index) => {
      if (imports.has(index)) return;
      const owner = shape.owner[index] ?? shape.headerOf[index];
      const from = symbolKey(file, owner === undefined ? (targets[index] ?? MODULE_LEVEL) : (owner.split(".")[0] as string));
      for (const match of line.matchAll(REFERENCE)) {
        const first = match[1] as string;
        const module = scope.modules.get(first);
        if (module !== undefined) refer(symbolKey(module, match[2] ?? WHOLE_MODULE), from);
        const named = scope.names.get(first);
        if (named !== undefined) refer(symbolKey(named[0], named[1]), from);
        if (top.has(first)) refer(symbolKey(file, first), from);
        for (const star of scope.star) refer(symbolKey(star, first), from);
      }
    });
  }
  return { referrers, definitions };
}

export function symbolReach(index: SymbolIndex, file: string, symbols: string[]): SymbolReach {
  const reached = new Set<string>();
  const files = new Map<string, string>();
  const moduleLevel = new Map<string, string>();
  const queue = symbols.map((symbol) => symbolKey(file, symbol.split(".")[0] as string));
  for (const key of queue) reached.add(key);
  while (queue.length > 0) {
    const key = queue.shift() as string;
    const [module] = splitKey(key);
    if (!files.has(module)) files.set(module, key);
    for (const from of [...(index.referrers.get(key) ?? []), ...(index.referrers.get(symbolKey(module, WHOLE_MODULE)) ?? [])]) {
      const [referrer, symbol] = splitKey(from);
      if (symbol === MODULE_LEVEL) {
        if (!moduleLevel.has(referrer)) moduleLevel.set(referrer, key);
        continue;
      }
      if (reached.has(from)) continue;
      reached.add(from);
      queue.push(from);
    }
  }
  return { symbols: reached, files, moduleLevel };
}
