import { posix, relative, resolve, sep } from "node:path";
import { buildGraph, dependencies, type Graph, repoSource, type Source } from "./dep-graph.js";
import { hookModules } from "./pack-hub.js";
import { SCENES, SMOKE_ENTRIES, type SceneScript } from "./smoke-list.js";

export type Group = "vitest" | "bridge" | "scenes";

export const GROUPS: Group[] = ["vitest", "bridge", "scenes"];

export type Rule = { groups: Group[]; reason: string };

export const KNOWN_TYPES = /\.(ts|mts|mjs|js|cjs|py|sh|awk|rs|md|json|jsonl|toml|txt|ya?ml|lock|png|pickle|gitignore|gitattributes|npmrc)$/;

const CORE = "bridge/blendworks_bridge/core/";
const RENDER_PACK = "bridge/blendworks_bridge/packs/render/";
const SCRIPT_DYNAMIC = /\bimport\(\s*(?!["'][^"'$]*["']\s*\))|\brequire\(\s*(?!["'])/;
const PYTHON_DYNAMIC = /\bimportlib\.import_module\(|\b__import__\(|\brunpy\.run_(?:path|module)\(|\bspec_from_file_location\(|\bexec\(\s*(?:open|compile)\(/;
const VITEST_TEST = /^test\/.*\.test\.ts$/;
const BRIDGE_TEST = /^bridge\/tests\/test_[^/]*\.py$/;
const SCENE_FIXTURES = /^test\/fixtures\/smoke[^/]*\//;
const CODE = /\.(ts|mts|mjs|js|cjs|py|sh|awk)$/;
const RUNNER = /^(scripts|src)\//;
const REFERENCES = "scripts/smoke-references/";

export type GroupContext = {
  graph: Graph;
  source: Source;
  hooks: Set<string>;
  smokeTooling: Set<string>;
  sceneHelpers: Set<string>;
  scenes: SceneScript[];
};

export function groupContext(graph: Graph, source: Source, scenes: SceneScript[] = SCENES): GroupContext {
  const present = scenes.filter((scene) => source.files.includes(scene.script));
  const scripts = new Set(present.map((scene) => scene.script));
  const smokeTooling = new Set(SMOKE_ENTRIES.filter((entry) => source.files.includes(entry)).flatMap((entry) => [...toolingOf(graph, entry, scripts)]));
  const sceneHelpers = new Set<string>();
  for (const scene of present) for (const file of sceneDependencies(graph, scene.script)) if (file.startsWith("scenes/") && !scripts.has(file)) sceneHelpers.add(file);
  return { graph, source, hooks: new Set(hookModules(source.files, source.read)), smokeTooling, sceneHelpers, scenes: present };
}

function toolingOf(graph: Graph, start: string, stops: Set<string>): Set<string> {
  const seen = new Set<string>([start]);
  const queue = [start];
  while (queue.length > 0) {
    const current = queue.shift() as string;
    for (const [file, kind] of graph.edges.get(current) ?? []) {
      const loaded = RUNNER.test(file) && (kind === "import" || (kind === "path" && !CODE.test(file)));
      if (!loaded || seen.has(file) || stops.has(file) || isTest(file)) continue;
      seen.add(file);
      queue.push(file);
    }
  }
  return seen;
}

export function sceneDependencies(graph: Graph, script: string): Set<string> {
  return dependencies(graph, script, false);
}

export function hasDynamicImport(file: string, text: string): boolean {
  if (file.endsWith(".py")) return PYTHON_DYNAMIC.test(text);
  return /\.(ts|mts|mjs|js|cjs)$/.test(file) && SCRIPT_DYNAMIC.test(text);
}

function isTest(file: string): boolean {
  return testGroup(file) !== undefined;
}

function testGroup(file: string): Group | undefined {
  if (VITEST_TEST.test(file)) return "vitest";
  if (BRIDGE_TEST.test(file)) return "bridge";
  return undefined;
}

export function wholeRule(file: string, texts: string[], context: GroupContext): Rule | undefined {
  const all = (reason: string): Rule => ({ groups: GROUPS, reason });
  if (file.startsWith(".github/")) return all("the CI workflow");
  if (!KNOWN_TYPES.test(posix.basename(file))) return all("a file type the map does not know");
  if (file.startsWith(CORE)) return all("the bridge core, which every command runs through");
  if (context.hooks.has(file)) return all("a hook contribution, which the core calls in every command");
  if (context.graph.native.has(file)) return all("the native kernels");
  if (texts.some((text) => hasDynamicImport(file, text))) {
    const own = testGroup(file);
    return own === undefined ? all("it imports modules by a computed name") : { groups: [own], reason: "a test that imports modules by a computed name" };
  }
  if (file.startsWith("test/") && !VITEST_TEST.test(file)) return { groups: SCENE_FIXTURES.test(file) ? GROUPS : ["vitest"], reason: SCENE_FIXTURES.test(file) ? "a shared smoke fixture or the platform statistics" : "a vitest helper or fixture" };
  if (file.startsWith("bridge/tests/") && !BRIDGE_TEST.test(file)) return { groups: ["bridge"], reason: "a bridge test helper" };
  if (file.startsWith(REFERENCES)) return { groups: ["scenes"], reason: "the smoke references" };
  if (file.startsWith(RENDER_PACK)) return { groups: ["scenes"], reason: "the render pack, which renders every scene" };
  if (context.smokeTooling.has(file)) return { groups: ["scenes"], reason: "the smoke tooling" };
  if (context.sceneHelpers.has(file)) return { groups: ["scenes"], reason: "a module the smoke scenes share" };
  return undefined;
}

export function scenesReached(file: string, reach: Iterable<string>, context: GroupContext): string[] {
  const reached = new Set([file, ...reach]);
  return context.scenes.filter((scene) => reached.has(scene.script)).map((scene) => scene.name);
}

export type DispatchCheck = { command: string; module: string | undefined };

export function undeclaredCommands(graph: Graph, script: string, commands: string[]): DispatchCheck[] {
  const derived = sceneDependencies(graph, script);
  return [...new Set(commands)].sort().map((command) => ({ command, module: graph.commands.get(command) })).filter((entry) => entry.module === undefined || !derived.has(entry.module));
}

export function derivedDispatch(root: string): (script: string, commands: string[]) => string[] {
  let graph: Graph | undefined;
  return (script, commands) => {
    graph ??= buildGraph(repoSource(root));
    const file = relative(root, resolve(root, script)).split(sep).join("/");
    if (!graph.files.includes(file)) return [];
    return undeclaredCommands(graph, file, commands).map((entry) => `${script}: ran ${entry.command}${entry.module === undefined ? ", which no command module registers by a literal name" : ` from ${entry.module}`}, but its derived dependencies do not cover that, so an affected run could skip this scene`);
  };
}
