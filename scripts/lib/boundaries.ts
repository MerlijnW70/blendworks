import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { repoRoot } from "./paths.js";

export const BASELINE_PATH = "test/fixtures/boundary-baseline.json";
export const BRIDGE_FOLDER = "bridge/blendworks_bridge";
export const PACKS_FOLDER = `${BRIDGE_FOLDER}/packs`;
export const UPDATE_COMMAND = "npx tsx scripts/boundaries.mjs --update";
export const KINDS = ["core", "foundation", "domain"] as const;

export type Kind = (typeof KINDS)[number];
export type Layer = { id: string; kind: Kind | undefined; requires: string[]; reasons: Record<string, string> };
export type Module = { id: string; layer: string | undefined; path: string; lines: number; imports: string[] };
export type Violation = { importer: string; imported: string; rule: string };
export type CoreBudget = { modules: number; lines: number };
export type Baseline = { violations: Violation[]; coreBudget: CoreBudget };
export type Found = { level: number; module: string; names: string[] };
export type Scan = { violations: Violation[]; pairs: Map<string, number>; rules: Map<string, number> };

const MANIFEST_LAYER = /^layer\s*=\s*"([^"]*)"\s*$/m;
const MANIFEST_REQUIRES = /^requires\s*=\s*\[([^\]]*)\]/m;
const REASONS_TABLE = /^\[reasons\]\s*$([\s\S]*?)(?=^\[|(?![\s\S]))/m;
const REASON = /^([A-Za-z0-9_]+)\s*=\s*"((?:\\.|[^"\\])*)"\s*$/gm;
export const MOST_DOMAIN_REQUIRES = 2;

export function manifestRequires(text: string): string[] {
  return [...(MANIFEST_REQUIRES.exec(text)?.[1] ?? "").matchAll(/"([^"]+)"/g)].map((match) => match[1] ?? "");
}

export function manifestReasons(text: string): Record<string, string> {
  const table = REASONS_TABLE.exec(text)?.[1] ?? "";
  return Object.fromEntries([...table.matchAll(REASON)].map((match) => [match[1] ?? "", (match[2] ?? "").trim()]));
}

export function readLayers(root: string = repoRoot): Layer[] {
  const folder = join(root, PACKS_FOLDER);
  const packs = existsSync(folder) ? readdirSync(folder).filter((name) => statSync(join(folder, name)).isDirectory() && name !== "__pycache__").sort() : [];
  return [
    { id: "core", kind: "core", requires: [], reasons: {} },
    ...packs.map((id): Layer => {
      const manifest = join(folder, id, "pack.toml");
      const text = existsSync(manifest) ? readFileSync(manifest, "utf8") : "";
      const kind = MANIFEST_LAYER.exec(text)?.[1];
      return { id, kind: kind === "foundation" || kind === "domain" ? kind : undefined, requires: manifestRequires(text), reasons: manifestReasons(text) };
    }),
  ];
}

export function readBaseline(root: string = repoRoot): Baseline | undefined {
  return existsSync(join(root, BASELINE_PATH)) ? (JSON.parse(readFileSync(join(root, BASELINE_PATH), "utf8")) as Baseline) : undefined;
}

const TRIPLE_QUOTED = /("""[\s\S]*?"""|'{3}[\s\S]*?'{3})/g;
const RELATIVE_IMPORT = /^[ \t]*from[ \t]+(\.+)([A-Za-z0-9_.]*)[ \t]+import[ \t]+(\([^)]*\)|[^\n]*)/gm;

export function relativeImports(source: string): Found[] {
  const code = source.replace(/\r\n/g, "\n").replace(TRIPLE_QUOTED, '""');
  return [...code.matchAll(RELATIVE_IMPORT)].map((match) => {
    const list = (match[3] ?? "").replace(/[()]/g, " ");
    const names = list.split(",").map((part) => part.trim().split(/\s+/)[0] ?? "").filter((name) => /^[A-Za-z_]\w*$/.test(name));
    return { level: (match[1] ?? "").length, module: match[2] ?? "", names };
  });
}

function asModule(parts: string[], known: Set<string>): string | undefined {
  const id = parts.join("/");
  if (id !== "" && known.has(id)) return id;
  const init = [...parts, "__init__"].join("/");
  return known.has(init) ? init : undefined;
}

export function resolveImport(found: Found, importer: string, known: Set<string>): string[] {
  const folder = importer.split("/").slice(0, -1);
  if (found.level - 1 > folder.length) throw new Error(`${importer}: a relative import leaves the bridge package`);
  const base = [...folder.slice(0, folder.length - (found.level - 1)), ...(found.module === "" ? [] : found.module.split("."))];
  const target = asModule(base, known);
  if (target !== undefined && !target.endsWith("__init__")) return [target];
  const named = found.names.map((name) => asModule([...base, name], known));
  return named.map((id) => id ?? target).filter((id): id is string => id !== undefined);
}

function pythonFiles(root: string, folder: string): string[] {
  const full = join(root, BRIDGE_FOLDER, folder);
  if (!existsSync(full)) return [];
  return readdirSync(full).sort().flatMap((name) => {
    const relative = folder === "" ? name : `${folder}/${name}`;
    if (name === "__pycache__") return [];
    if (statSync(join(full, name)).isDirectory()) return pythonFiles(root, relative);
    return name.endsWith(".py") ? [relative.replace(/\.py$/, "")] : [];
  });
}

export function layerOfPath(id: string): string | undefined {
  const parts = id.split("/");
  if (parts[0] === "core" && parts.length > 1) return "core";
  if (parts[0] === "packs" && parts.length > 2) return parts[1];
  return undefined;
}

export function bridgeModules(root: string = repoRoot): Module[] {
  const ids = pythonFiles(root, "");
  const known = new Set(ids);
  return ids.map((id) => {
    const text = readFileSync(join(root, BRIDGE_FOLDER, `${id}.py`), "utf8");
    const imports = relativeImports(text).flatMap((found) => resolveImport(found, id, known));
    const lines = text.replace(/\r\n/g, "\n").split("\n").length;
    return { id, layer: layerOfPath(id), path: `${BRIDGE_FOLDER}/${id}.py`, lines, imports: [...new Set(imports)].filter((target) => target !== id) };
  });
}

export function layerOf(module: Module, layers: Layer[]): Layer | undefined {
  return layers.find((layer) => layer.id === module.layer);
}

export function layerProblems(modules: Module[], layers: Layer[]): string[] {
  const problems: string[] = [];
  for (const layer of layers) if (layer.kind === undefined) problems.push(`${PACKS_FOLDER}/${layer.id}/pack.toml: missing, or its layer is not foundation or domain`);
  for (const module of modules) if (module.layer === undefined) problems.push(`${module.path}: sits outside core/ and packs/<id>/; every bridge module lives in the folder of its layer`);
  return problems;
}

export function ruleBroken(from: Layer, to: Layer): string | undefined {
  if (from.id === to.id || to.kind === "core" || (from.kind === "domain" && to.kind === "foundation")) return undefined;
  if (from.kind === "domain" && to.kind === "domain" && from.requires.includes(to.id)) return undefined;
  return `${from.kind}-imports-${to.kind}`;
}

export function requiresCycle(layers: Layer[]): string[] | undefined {
  const byId = new Map(layers.map((layer) => [layer.id, layer]));
  const done = new Set<string>();
  const path: string[] = [];
  const visit = (id: string): string[] | undefined => {
    if (done.has(id)) return undefined;
    if (path.includes(id)) return [...path.slice(path.indexOf(id)), id];
    path.push(id);
    for (const next of byId.get(id)?.requires ?? []) {
      const cycle = byId.has(next) ? visit(next) : undefined;
      if (cycle !== undefined) return cycle;
    }
    path.pop();
    done.add(id);
    return undefined;
  };
  for (const layer of layers) {
    const cycle = visit(layer.id);
    if (cycle !== undefined) return cycle;
  }
  return undefined;
}

export function requiresProblems(layers: Layer[]): string[] {
  const byId = new Map(layers.map((layer) => [layer.id, layer]));
  const problems: string[] = [];
  for (const layer of layers) {
    const manifest = `${PACKS_FOLDER}/${layer.id}/pack.toml`;
    for (const other of layer.requires) {
      const kind = byId.get(other)?.kind;
      if (kind === undefined || other === "core") problems.push(`${manifest}: requires ${other}, which is no pack`);
      else if (layer.kind === "foundation" && kind === "domain") problems.push(`${manifest}: requires the domain pack ${other}; a foundation pack requires foundation packs only`);
    }
    const domains = layer.kind === "domain" ? layer.requires.filter((other) => byId.get(other)?.kind === "domain") : [];
    const unreasoned = domains.filter((other) => (layer.reasons[other] ?? "") === "");
    if (domains.length > MOST_DOMAIN_REQUIRES && unreasoned.length > 0) problems.push(`${manifest}: requires ${domains.length} domain packs, more than ${MOST_DOMAIN_REQUIRES}, without a reason for ${unreasoned.join(", ")} under [reasons]`);
  }
  const cycle = requiresCycle(layers);
  if (cycle !== undefined) problems.push(`the packs require each other in a cycle: ${cycle.join(" -> ")}`);
  return problems;
}

export function compare(a: Violation, b: Violation): number {
  return `${a.importer}|${a.imported}`.localeCompare(`${b.importer}|${b.imported}`);
}

function bump(counts: Map<string, number>, key: string): void {
  counts.set(key, (counts.get(key) ?? 0) + 1);
}

export function scan(modules: Module[], layers: Layer[]): Scan {
  const layerById = new Map(modules.map((module) => [module.id, layerOf(module, layers)] as const));
  const result: Scan = { violations: [], pairs: new Map(), rules: new Map() };
  for (const module of modules) {
    const from = layerById.get(module.id);
    for (const target of module.imports) {
      const to = layerById.get(target);
      const rule = from === undefined || to === undefined ? undefined : ruleBroken(from, to);
      if (from === undefined || to === undefined || rule === undefined) continue;
      result.violations.push({ importer: module.id, imported: target, rule });
      bump(result.pairs, `${from.id} -> ${to.id}`);
      bump(result.rules, rule);
    }
  }
  result.violations.sort(compare);
  return result;
}

const keyOf = (violation: Violation): string => `${violation.importer} -> ${violation.imported} (${violation.rule})`;

export function newViolations(found: Violation[], baseline: Violation[]): string[] {
  const known = new Set(baseline.map(keyOf));
  return found.map(keyOf).filter((key) => !known.has(key));
}

export function fixedViolations(found: Violation[], baseline: Violation[]): string[] {
  const present = new Set(found.map(keyOf));
  return baseline.map(keyOf).filter((key) => !present.has(key));
}

export function coreSize(modules: Module[], layers: Layer[]): CoreBudget {
  const core = modules.filter((module) => layerOf(module, layers)?.kind === "core");
  return { modules: core.length, lines: core.reduce((total, module) => total + module.lines, 0) };
}

export function budgetProblems(size: CoreBudget, budget: CoreBudget): string[] {
  const problems: string[] = [];
  if (size.modules > budget.modules) problems.push(`the core has ${size.modules} modules, over its budget of ${budget.modules}; move code out of the core, the budget never grows`);
  if (size.lines > budget.lines) problems.push(`the core has ${size.lines} lines, over its budget of ${budget.lines}; move code out of the core, the budget never grows`);
  return problems;
}

export function report(result: Scan, size: CoreBudget, budget: CoreBudget): string {
  const table = (counts: Map<string, number>): string[] => [...counts].sort(([a], [b]) => a.localeCompare(b)).map(([name, count]) => `  ${name}: ${count}`);
  return [
    `violations: ${result.violations.length}`,
    "per rule:",
    ...table(result.rules),
    "per pack pair:",
    ...table(result.pairs),
    `core: ${size.modules} modules of ${budget.modules}, ${size.lines} lines of ${budget.lines}`,
  ].join("\n");
}

export function coreImports(violations: Violation[]): string[] {
  return violations.filter((violation) => violation.rule.startsWith("core-imports-")).map((violation) => `the core imports a pack: ${violation.importer} -> ${violation.imported}; the core never imports a pack, a pack adds to a core hook instead`);
}

export type Check = { problems: string[]; stale: string[]; text: string; result: Scan; size: CoreBudget };

export function checkBoundaries(root: string = repoRoot): Check {
  const modules = bridgeModules(root);
  const layers = readLayers(root);
  const result = scan(modules, layers);
  const size = coreSize(modules, layers);
  const baseline = readBaseline(root) ?? { violations: [], coreBudget: size };
  const problems = [...layerProblems(modules, layers), ...requiresProblems(layers), ...newViolations(result.violations, baseline.violations).map((key) => `new violation: ${key}; remove the import, the baseline never grows`), ...budgetProblems(size, baseline.coreBudget), ...coreImports(result.violations)];
  const stale = fixedViolations(result.violations, baseline.violations).map((key) => `in the baseline but no longer occurs: ${key}; run ${UPDATE_COMMAND} so the baseline shrinks`);
  return { problems, stale, text: report(result, size, baseline.coreBudget), result, size };
}
