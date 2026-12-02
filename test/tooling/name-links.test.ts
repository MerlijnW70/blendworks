import { describe, expect, it } from "vitest";
import { buildGraph, repoSource, searchRootProblems, type Source } from "../../scripts/lib/dep-graph.js";
import { nameProblems } from "../../scripts/lib/name-links.js";

const BRIDGE = "bridge/blendworks_bridge";

const FILES: Record<string, string> = {
  "package.json": '{"scripts":{"smoke":"npm run test:bridge -- test_shapes"}}',
  [`${BRIDGE}/core/registry.py`]: "COMMANDS = {}\n",
  [`${BRIDGE}/core/transport.py`]: 'def quit(request):\n    return request.get("cmd") != "quit"\n',
  [`${BRIDGE}/packs/shape/pack.toml`]: 'id = "shape"\nrequires = []\ncommands = ["move"]\n',
  [`${BRIDGE}/packs/shape/commands/move.py`]: 'from ....core.registry import command\n\n\n@command("move")\ndef move(args):\n    return args\n',
  "bridge/tests/test_shapes.py": 'def test_move(bridge):\n    bridge.ok("move", name="a")\n    bridge.refuse("no_such_command")\n',
  "bridge/tests/fixtures/journal.jsonl": '{"seq":1,"cmd":"move","args":{}}\n',
  "src/mcp/routing/names.ts": 'export const CALL_TOOL = "blender_call";\n',
  "src/mcp/hint.ts": 'export const FALLBACK = "blender_call";\nexport const TOOL = "blender_move";\n',
  "scripts/lib/slow.ts": 'export const SLOW = { "test_shapes.py": "builds every shape" };\n',
  "test/fixtures/tool-listing.json": '[{"name":"blender_move"},{"name":"library_search"}]',
  "test/judge/probe.py": 'import os\nimport sys\n\nHERE = os.path.dirname(os.path.abspath(__file__))\nsys.path.insert(0, os.path.join(HERE, "..", "..", "bridge"))\n',
  "bench/a/config.json": "{}",
  "bench/b/config.json": "{}",
  "bench/a/run.py": 'import os\n\nCONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")\nNAME = "config.json"\n',
};

function source(files: Record<string, string>): Source {
  return { files: Object.keys(files).sort(), read: (file) => files[file] };
}

function renamed(from: string, to: string, files: Record<string, string> = FILES): Record<string, string> {
  return Object.fromEntries(Object.entries(files).map(([file, text]) => [file.replace(from, to), text]));
}

function edited(file: string, from: string, to: string): Record<string, string> {
  return { ...FILES, [file]: (FILES[file] as string).replace(from, to) };
}

describe("names resolve through declared links", () => {
  it("finds no unresolved name and no missing sys.path root in a consistent tree, and none in the real repository", () => {
    expect(nameProblems(source(FILES))).toEqual([]);
    expect(searchRootProblems(source(FILES))).toEqual([]);
    expect(nameProblems(repoSource())).toEqual([]);
    expect(searchRootProblems(repoSource())).toEqual([]);
  });

  it("fails when a command is renamed without updating the tests and journals that call it", () => {
    const files = edited(`${BRIDGE}/packs/shape/pack.toml`, '"move"', '"shift"');
    const problems = nameProblems(source({ ...files, [`${BRIDGE}/packs/shape/commands/move.py`]: (FILES[`${BRIDGE}/packs/shape/commands/move.py`] as string).replace('"move"', '"shift"') }));
    expect(problems).toEqual([
      "bridge/tests/fixtures/journal.jsonl:1: command move names no registered command",
      "bridge/tests/test_shapes.py:2: command move names no registered command",
      "src/mcp/hint.ts:2: tool blender_move names no listed tool",
    ]);
  });

  it("fails when a bridge test file is renamed without updating the scripts that start it", () => {
    expect(nameProblems(source(renamed("bridge/tests/test_shapes.py", "bridge/tests/test_forms.py")))).toEqual([
      "package.json:1: bridge test test_shapes names no file in bridge/tests",
      "scripts/lib/slow.ts:1: bridge test test_shapes names no file in bridge/tests",
    ]);
  });

  it("fails when a tool name is renamed without updating its users", () => {
    const files = edited("src/mcp/routing/names.ts", "blender_call", "blender_run");
    expect(nameProblems(source(files))).toEqual(["src/mcp/hint.ts:1: tool blender_call names no listed tool"]);
  });

  it("fails when a folder put on sys.path no longer exists", () => {
    const files = edited("test/judge/probe.py", '"..", "..", "bridge"', '"..", "..", "bridges"');
    expect(searchRootProblems(source(files))).toEqual(['test/judge/probe.py:5: puts os.path.join(HERE, "..", "..", "bridges") on sys.path, which names bridges, no folder of the repository']);
  });

  it("links a command, a journal and a bridge test name to the module or file they resolve to", () => {
    const graph = buildGraph(source(FILES));
    expect(graph.edges.get("bridge/tests/fixtures/journal.jsonl")?.has(`${BRIDGE}/packs/shape/commands/move.py`)).toBe(true);
    expect(graph.edges.get("bridge/tests/test_shapes.py")?.has(`${BRIDGE}/packs/shape/commands/move.py`)).toBe(true);
    expect(graph.edges.get("scripts/lib/slow.ts")?.has("bridge/tests/test_shapes.py")).toBe(true);
  });

  it("links a bare file name only to the file its path resolves to, not to every file of that name", () => {
    const graph = buildGraph(source(FILES));
    expect([...(graph.edges.get("bench/a/run.py")?.keys() ?? [])].filter((file) => file.endsWith("config.json"))).toEqual(["bench/a/config.json"]);
  });
});
