import { callArguments, pythonResolver, type Source } from "./dep-graph.js";
import { hookModules } from "./pack-hub.js";
import { ANY_MODULE } from "./graph-walk.js";
import { moduleScope, type PyShape, pythonShape, stripStrings } from "./python-shape.js";

const CORE = "bridge/blendworks_bridge/core";
const HOOKS = `${CORE}/hooks.py`;
const REGISTRATION = /^(\w+)\.(\w+)(?:\.(\w+))?\(/gm;
const REFERENCE = /([A-Za-z_]\w*)(?:\s*\.\s*([A-Za-z_]\w*))?/g;

export type HookLink = { caller: string; uses: Set<string>; symbols: Set<string> };

type Module = { text: string; lines: string[]; shape: PyShape; scope: ReturnType<typeof moduleScope> };

function bodyOf(module: Module, name: string): string | undefined {
  const own = module.shape.functions.filter((fn) => (fn.inClass === undefined ? fn.name === name : fn.inClass === name));
  if (own.length === 0) return undefined;
  return own.flatMap((fn) => [...fn.header, ...fn.body].map((index) => module.lines[index] ?? "")).join("\n");
}

export function executedCode(source: Source, file: string, code: string): { modules: Set<string>; symbols: Set<string> } {
  const resolve = pythonResolver(source.files);
  const modules = new Map<string, Module>();
  const load = (path: string): Module | undefined => {
    if (!modules.has(path)) {
      const text = source.read(path);
      if (text === undefined) return undefined;
      modules.set(path, { text, lines: text.split("\n"), shape: pythonShape(text), scope: moduleScope(path, text, resolve) });
    }
    return modules.get(path);
  };
  const used = new Set<string>();
  const seen = new Set<string>();
  const enter = (path: string, symbol: string): void => {
    used.add(path);
    const key = `${path}:${symbol}`;
    if (seen.has(key)) return;
    seen.add(key);
    const module = load(path);
    const body = module === undefined ? undefined : bodyOf(module, symbol);
    if (module !== undefined && body !== undefined) visit(path, module, body);
  };
  const visit = (path: string, module: Module, snippet: string): void => {
    if (/\bCOMMANDS\b/.test(snippet)) used.add(ANY_MODULE);
    for (const match of stripStrings(snippet).matchAll(REFERENCE)) {
      const first = match[1] as string;
      const imported = module.scope.modules.get(first);
      if (imported !== undefined) enter(imported, match[2] ?? "");
      const named = module.scope.names.get(first);
      if (named !== undefined) enter(named[0], named[1]);
      for (const star of module.scope.star) enter(star, first);
      if (bodyOf(module, first) !== undefined) enter(path, first);
    }
  };
  const start = load(file);
  if (start !== undefined) visit(file, start, code);
  return { modules: used, symbols: seen };
}

export function hookLinks(source: Source): Map<string, HookLink[]> {
  const bridge = source.files.filter((file) => file.startsWith("bridge/blendworks_bridge/") && file.endsWith(".py"));
  const resolve = pythonResolver(source.files);
  const links = new Map<string, HookLink[]>();
  for (const contribution of hookModules(source.files, source.read)) {
    const text = source.read(contribution) ?? "";
    const scope = moduleScope(contribution, text, resolve);
    for (const match of text.matchAll(REGISTRATION)) {
      const registry = scope.modules.get(match[1] as string);
      if (registry === undefined || !registry.startsWith(`${CORE}/`)) continue;
      const open = (match.index ?? 0) + match[0].length - 1;
      const { modules: uses, symbols } = executedCode(source, contribution, callArguments(text, open).join(","));
      const point = new RegExp(String.raw`\b${match[2] as string}\b(?!\s*\.\s*add\()`);
      const callers = registry === HOOKS ? bridge.filter((file) => file !== HOOKS && file !== contribution && point.test(source.read(file) ?? "")) : [registry];
      for (const target of uses) for (const caller of callers) if (caller !== target && target !== ANY_MODULE) links.set(target, [...(links.get(target) ?? []), { caller, uses, symbols }]);
    }
  }
  return links;
}
