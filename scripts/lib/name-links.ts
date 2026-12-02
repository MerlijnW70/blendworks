import { posix } from "node:path";

export type NameSource = { files: string[]; read: (file: string) => string | undefined };

export type NameKind = "command" | "tool" | "bridge test";

export type NameUse = { file: string; line: number; kind: NameKind; name: string };

export type Names = { commands: Map<string, string>; tools: Set<string>; bridgeTests: Map<string, string>; transport: Set<string> };

export const TOOL_LISTING = "test/fixtures/tool-listing.json";
export const TOOL_PREFIXES = ["blender_", "library_"];
export const TRANSPORT_FILE = "bridge/blendworks_bridge/core/transport.py";
export const BRIDGE_TEST_FOLDER = "bridge/tests";
export const BRIDGE_TEST_NAME = /^test_\w+(\.py)?$/;

export function bridgeTestFile(name: string): string {
  return `${BRIDGE_TEST_FOLDER}/${name.replace(/\.py$/, "")}.py`;
}

const COMMAND_MODULE = /^bridge\/blendworks_bridge\/(core|packs\/\w+)\/commands\/\w+\.py$/;
const MANIFEST = /^bridge\/blendworks_bridge\/packs\/(\w+)\/pack\.toml$/;
const BRIDGE_TEST = /^bridge\/tests\/(test_\w+)\.py$/;
const SUCCEEDING_CALL = /\b(?:bridge|session)\.ok\(\s*(["'])([a-z][a-z0-9_]*)\1/g;
const JOURNAL_FIELD = /"cmd"\s*:\s*"([a-z][a-z0-9_]*)"/g;
const SCRIPT = /\.(ts|mts|mjs|js|cjs)$/;
const ROUTER_NAMES = "src/mcp/routing/names.ts";
const ROUTER_TOOL = /=\s*"((?:blender|library)_[a-z0-9_]+)"/g;
const TOOL_NAME = /["'`]((?:blender|library)_[a-z0-9_]+)["'`]/g;
const STARTS_BRIDGE_TESTS = /^(scripts|\.github)\/|^package\.json$/;
const BRIDGE_RUN = /test:bridge\s+--\s+([\w. ]+)/g;
const TRANSPORT_COMMAND = /request\.get\("cmd"\)\s*[!=]=\s*"([a-z_]+)"/g;
const LITERAL = /["'`]([^"'`]*)["'`]/g;

function lineOf(text: string, at: number): number {
  return text.slice(0, at).split("\n").length;
}

function manifestCommands(text: string): string[] {
  const list = /^commands\s*=\s*\[([^\]]*)\]/m.exec(text)?.[1] ?? "";
  return [...list.matchAll(/"([A-Za-z0-9_]+)"/g)].map((match) => match[1] ?? "");
}

export function declaredNames(source: NameSource): Names {
  const decorated = new Map<string, string>();
  for (const file of source.files.filter((name) => COMMAND_MODULE.test(name))) {
    for (const match of (source.read(file) ?? "").matchAll(/@command\(\s*["']([A-Za-z0-9_]+)["']/g)) decorated.set(match[1] ?? "", file);
  }
  const commands = new Map<string, string>();
  for (const [name, file] of decorated) if (file.startsWith("bridge/blendworks_bridge/core/")) commands.set(name, file);
  for (const manifest of source.files.filter((name) => MANIFEST.test(name))) {
    const pack = MANIFEST.exec(manifest)?.[1] ?? "";
    for (const name of manifestCommands(source.read(manifest) ?? "")) {
      const file = decorated.get(name);
      if (file?.startsWith(`bridge/blendworks_bridge/packs/${pack}/`)) commands.set(name, file);
    }
  }
  const listing = source.read(TOOL_LISTING);
  const listed = listing === undefined ? [] : (JSON.parse(listing) as { name: string }[]).map((tool) => tool.name);
  const router = [...(source.read(ROUTER_NAMES) ?? "").matchAll(ROUTER_TOOL)].map((match) => match[1] ?? "");
  const tools = new Set([...listed.filter((name) => !name.startsWith("blender_")), ...router, ...[...commands.keys()].map((name) => `blender_${name}`)]);
  const bridgeTests = new Map(source.files.flatMap((file): [string, string][] => {
    const name = BRIDGE_TEST.exec(file)?.[1];
    return name === undefined ? [] : [[name, file]];
  }));
  const transport = new Set([...(source.read(TRANSPORT_FILE) ?? "").matchAll(TRANSPORT_COMMAND)].map((match) => match[1] ?? ""));
  return { commands, tools, bridgeTests, transport };
}

export function nameUses(file: string, text: string): NameUse[] {
  const uses: NameUse[] = [];
  const add = (kind: NameKind, name: string, at: number): void => {
    uses.push({ file, line: lineOf(text, at), kind, name });
  };
  if (file.endsWith(".py")) for (const match of text.matchAll(SUCCEEDING_CALL)) add("command", match[2] ?? "", match.index ?? 0);
  if (file.endsWith(".jsonl")) for (const match of text.matchAll(JOURNAL_FIELD)) add("command", match[1] ?? "", match.index ?? 0);
  if (SCRIPT.test(file) && !file.startsWith("test/")) for (const match of text.matchAll(TOOL_NAME)) add("tool", match[1] ?? "", match.index ?? 0);
  if (STARTS_BRIDGE_TESTS.test(file)) {
    for (const literal of text.matchAll(LITERAL)) if (BRIDGE_TEST_NAME.test(literal[1] ?? "")) add("bridge test", (literal[1] ?? "").replace(/\.py$/, ""), literal.index ?? 0);
    for (const run of text.matchAll(BRIDGE_RUN)) for (const name of (run[1] ?? "").split(/\s+/)) if (BRIDGE_TEST_NAME.test(name)) add("bridge test", name.replace(/\.py$/, ""), run.index ?? 0);
  }
  return uses;
}

export function resolveUse(use: NameUse, names: Names): string | undefined {
  if (use.kind === "command") return names.commands.get(use.name) ?? (names.transport.has(use.name) ? TRANSPORT_FILE : undefined);
  if (use.kind === "bridge test") return names.bridgeTests.get(use.name);
  if (!names.tools.has(use.name)) return undefined;
  return names.commands.get(use.name.slice("blender_".length)) ?? TOOL_LISTING;
}

export function nameLinks(source: NameSource, names: Names = declaredNames(source)): Map<string, string[]> {
  const out = new Map<string, string[]>();
  for (const file of source.files) {
    const text = source.read(file);
    if (text === undefined || file === TOOL_LISTING) continue;
    const targets = nameUses(file, text).flatMap((use) => resolveUse(use, names) ?? []).filter((target) => target !== file && target !== TOOL_LISTING);
    if (targets.length > 0) out.set(file, [...new Set(targets)].sort());
  }
  return out;
}

export function nameProblems(source: NameSource, names: Names = declaredNames(source)): string[] {
  const problems: string[] = [];
  for (const file of source.files) {
    const text = source.read(file);
    if (text === undefined || file === TOOL_LISTING || posix.basename(file).startsWith(".")) continue;
    for (const use of nameUses(file, text)) {
      if (resolveUse(use, names) === undefined) problems.push(`${use.file}:${use.line}: ${use.kind} ${use.name} names no ${use.kind === "tool" ? "listed tool" : use.kind === "command" ? "registered command" : "file in bridge/tests"}`);
    }
  }
  return problems;
}
