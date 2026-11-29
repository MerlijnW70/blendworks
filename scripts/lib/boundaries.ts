import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { repoRoot } from "./paths.js";

export const LAYERS_PATH = "scripts/boundary-layers.json";
export const BASELINE_PATH = "test/fixtures/boundary-baseline.json";
export const BRIDGE_FOLDER = "bridge/blendworks_bridge";
export const UPDATE_COMMAND = "npx tsx scripts/boundaries.mjs --update";
export const KINDS = ["core", "foundation", "domain"] as const;

export type Kind = (typeof KINDS)[number];
export type Layer = { id: string; kind: Kind; blurb: string; match: string[] };
export type Module = { id: string; stem: string; path: string; lines: number; imports: string[] };
export type Violation = { importer: string; imported: string; rule: string };
export type CoreBudget = { modules: number; lines: number };
export type Baseline = { violations: Violation[]; coreBudget: CoreBudget };
export type Found = { level: number; module: string; names: string[] };
export type Scan = { violations: Violation[]; pairs: Map<string, number>; rules: Map<string, number> };

function readJson<T>(root: string, path: string): T {
  return JSON.parse(readFileSync(join(root, path), "utf8")) as T;
}

export function readLayers(root: string = repoRoot): Layer[] {
  return readJson<{ layers: Layer[] }>(root, LAYERS_PATH).layers;
}

export function readBaseline(root: string = repoRoot): Baseline | undefined {
  return existsSync(join(root, BASELINE_PATH)) ? readJson<Baseline>(root, BASELINE_PATH) : undefined;
}

const TRIPLE_QUOTED = /("""[\s\S]*?"""|'{3}[\s\S]*?'{3})/g;
const RELATIVE_IMPORT = /^[ \t]*from[ \t]+(\.+)([A-Za-z0-9_]*)[A-Za-z0-9_.]*[ \t]+import[ \t]+(\([^)]*\)|[^\n]*)/gm;

export function relativeImports(source: string): Found[] {
  const code = source.replace(/\r\n/g, "\n").replace(TRIPLE_QUOTED, '""');
  return [...code.matchAll(RELATIVE_IMPORT)].map((match) => {
    const list = (match[3] ?? "").replace(/[()]/g, " ");
    const names = list.split(",").map((part) => part.trim().split(/\s+/)[0] ?? "").filter((name) => /^[A-Za-z_]\w*$/.test(name));
    return { level: (match[1] ?? "").length, module: match[2] ?? "", names };
  });
}

export function resolveImport(found: Found, importer: string, known: Set<string>): string[] {
  const inCommands = importer.startsWith("commands/");
  if (found.level > 2 || (found.level === 2 && !inCommands)) throw new Error(`${importer}: a relative import leaves the bridge package`);
  const intoCommands = inCommands ? found.level === 1 : found.module === "commands";
  const folder = intoCommands ? "commands/" : "";
  const enters = !inCommands && found.module === "commands";
  const candidates = found.module !== "" && !enters ? [`${folder}${found.module}`] : found.names.map((name) => `${folder}${name}`);
  return candidates.filter((id) => known.has(id));
}

function pythonFiles(root: string, folder: string, prefix: string): string[] {
  const full = join(root, BRIDGE_FOLDER, folder);
  return existsSync(full) ? readdirSync(full).filter((name) => name.endsWith(".py")).sort().map((name) => `${prefix}${name.replace(/\.py$/, "")}`) : [];
}

export function bridgeModules(root: string = repoRoot): Module[] {
  const ids = [...pythonFiles(root, "", ""), ...pythonFiles(root, "commands", "commands/")];
  const known = new Set(ids);
  return ids.map((id) => {
    const text = readFileSync(join(root, BRIDGE_FOLDER, `${id}.py`), "utf8");
    const imports = relativeImports(text).flatMap((found) => resolveImport(found, id, known));
    const lines = text.replace(/\r\n/g, "\n").split("\n").length;
    return { id, stem: id.replace(/^commands\//, ""), path: `${BRIDGE_FOLDER}/${id}.py`, lines, imports: [...new Set(imports)].filter((target) => target !== id) };
  });
}

export function layersOf(module: Module, layers: Layer[]): Layer[] {
  return layers.filter((layer) => layer.match.some((pattern) => new RegExp(pattern).test(`py:${module.stem}`)));
}

export function layerProblems(modules: Module[], layers: Layer[]): string[] {
  const problems: string[] = [];
  for (const layer of layers) if (!KINDS.includes(layer.kind)) problems.push(`layer ${layer.id}: kind must be one of ${KINDS.join(", ")}`);
  if (new Set(layers.map((layer) => layer.id)).size !== layers.length) problems.push("two layers share an id");
  for (const module of modules) {
    const found = layersOf(module, layers);
    if (found.length === 0) problems.push(`${module.path}: matches no layer rule in ${LAYERS_PATH}`);
    if (found.length > 1) problems.push(`${module.path}: matches several layers (${found.map((layer) => layer.id).join(", ")})`);
  }
  return problems;
}

export function ruleBroken(from: Layer, to: Layer): string | undefined {
  if (from.id === to.id || to.kind === "core" || (from.kind === "domain" && to.kind === "foundation")) return undefined;
  return `${from.kind}-imports-${to.kind}`;
}

export function compare(a: Violation, b: Violation): number {
  return `${a.importer}|${a.imported}`.localeCompare(`${b.importer}|${b.imported}`);
}

function bump(counts: Map<string, number>, key: string): void {
  counts.set(key, (counts.get(key) ?? 0) + 1);
}

export function scan(modules: Module[], layers: Layer[]): Scan {
  const layerById = new Map(modules.map((module) => [module.id, layersOf(module, layers)[0]] as const));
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
  const core = modules.filter((module) => layersOf(module, layers)[0]?.kind === "core");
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

export type Check = { problems: string[]; stale: string[]; text: string; result: Scan; size: CoreBudget };

export function checkBoundaries(root: string = repoRoot): Check {
  const modules = bridgeModules(root);
  const layers = readLayers(root);
  const result = scan(modules, layers);
  const size = coreSize(modules, layers);
  const baseline = readBaseline(root) ?? { violations: [], coreBudget: size };
  const problems = [...layerProblems(modules, layers), ...newViolations(result.violations, baseline.violations).map((key) => `new violation: ${key}; remove the import, the baseline never grows`), ...budgetProblems(size, baseline.coreBudget)];
  const stale = fixedViolations(result.violations, baseline.violations).map((key) => `in the baseline but no longer occurs: ${key}; run ${UPDATE_COMMAND} so the baseline shrinks`);
  return { problems, stale, text: report(result, size, baseline.coreBudget), result, size };
}
