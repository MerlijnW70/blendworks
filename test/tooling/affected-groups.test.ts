import { describe, expect, it } from "vitest";
import { type Change, discoverTests, type Repo, selectAffected } from "../../scripts/lib/affected.js";
import { withIndirectBlender } from "../../scripts/lib/shard.js";
import { sceneDependencies, undeclaredCommands } from "../../scripts/lib/affected-groups.js";
import { buildGraph, type Source } from "../../scripts/lib/dep-graph.js";

const BRIDGE = "bridge/blendworks_bridge";
const CORE = `${BRIDGE}/core`;
const PACKS = `${BRIDGE}/packs`;

const FILES: Record<string, string> = {
  "package.json": "{}",
  "src/clock.ts": "export function now(): number {\n  return 1;\n}\n",
  "test/clock.test.ts": 'import { now } from "../src/clock.js";\nnow();\n',
  "test/carve.test.ts": 'import { useBlenderSlot } from "./setup/slot.js";\nimport { ask } from "./ask-helper.js";\nuseBlenderSlot();\nask("blender_carve");\n',
  "test/ask-helper.ts": "export function ask(tool: string): string {\n  return tool;\n}\n",
  "test/setup/slot.ts": "export function useBlenderSlot(): void {}\n",
  [`${CORE}/__init__.py`]: "from .handler import Handler\n",
  [`${CORE}/handler.py`]: "from . import commands\n\n\nclass Handler:\n    def __init__(self):\n        commands.load()\n",
  [`${CORE}/registry.py`]: "COMMANDS = {}\n\n\ndef command(name):\n    def register(run):\n        COMMANDS[name] = run\n        return run\n    return register\n",
  [`${CORE}/commands/__init__.py`]: "def load():\n    return None\n",
  [`${CORE}/ground.py`]: "def height(x):\n    return x\n",
  [`${CORE}/hooks.py`]: "class Hook:\n    def add(self, order, item):\n        return item\n\n\nAFTER = Hook()\n",
  [`${PACKS}/stone/pack.toml`]: 'id = "stone"\nrequires = []\ncommands = ["carve"]\n',
  [`${PACKS}/stone/shape.py`]: "def block(size):\n    return size * 2\n",
  [`${PACKS}/stone/commands/carve.py`]: 'from .. import shape\nfrom ....core.registry import command\n\n\n@command("carve")\ndef carve(args):\n    return shape.block(args["size"])\n',
  [`${PACKS}/garden/pack.toml`]: 'id = "garden"\nrequires = ["stone"]\nhooks = ["garden_hooks"]\ncommands = ["plant", "pave"]\n',
  [`${PACKS}/garden/garden_hooks.py`]: "from ....core import hooks\nfrom . import soil\n\n\ndef wet(item):\n    return soil.damp(item)\n\n\nhooks.AFTER.add(1, wet)\n",
  [`${PACKS}/garden/soil.py`]: "def damp(item):\n    return item\n",
  [`${PACKS}/garden/commands/plant.py`]: 'from ...stone import shape\nfrom ....core.registry import command\n\n\n@command("plant")\ndef plant(args):\n    return shape.block(1)\n',
  [`${PACKS}/garden/runner.py`]: "from ....core.registry import COMMANDS\n\n\ndef run(name, args):\n    return COMMANDS[name](args)\n",
  [`${PACKS}/garden/paving.py`]: 'from .runner import run\n\n\ndef lay():\n    return run("carve", {"size": 1})\n',
  [`${PACKS}/garden/commands/pave.py`]: 'from .. import paving\nfrom ....core.registry import command\n\n\n@command("pave")\ndef pave(args):\n    return paving.lay()\n',
  [`${PACKS}/sky/pack.toml`]: 'id = "sky"\nrequires = []\ncommands = ["set_sky"]\n',
  [`${PACKS}/sky/commands/sky.py`]: 'from ....core.registry import command\n\n\n@command("set_sky")\ndef set_sky(args):\n    return args\n',
  [`${PACKS}/render/pack.toml`]: 'id = "render"\nrequires = []\ncommands = ["render_final"]\n',
  [`${PACKS}/render/commands/final.py`]: 'from ....core.registry import command\n\n\n@command("render_final")\ndef render_final(args):\n    return args\n',
  "bridge/tests/harness.py": "from blendworks_bridge.core import Handler\n",
  "bridge/tests/calls.py": "def call(name):\n    return name\n",
  "bridge/tests/test_stone.py": 'from harness import Handler\n\nHandler()\nbridge_call = ("carve", {"size": 1})\n',
  "bridge/tests/test_garden.py": 'from harness import Handler\n\nHandler()\nbridge_call = ("plant", {})\n',
  "bridge/tests/test_paving.py": 'from harness import Handler\n\nHandler()\nbridge_call = ("pave", {})\n',
  "bridge/tests/test_sky.py":'from harness import Handler\n\nHandler()\nbridge_call = ("set_sky", {})\n',
  "scenes/kit.py": "def frame(cmd):\n    return cmd\n",
  "scenes/quarry.py": 'import kit\nfrom blendworks_bridge.core import Handler\n\ncmd = Handler()\ncmd("carve", size=2)\ncmd("render_final")\n',
  "scenes/dusk.py": 'import kit\nfrom blendworks_bridge.core import Handler\n\ncmd = Handler()\ncmd("set_sky")\ncmd("render_final")\n',
  "scripts/smoke-scenes.mjs": 'import { run } from "./lib/smoke-run.js";\nrun("scripts/smoke-references");\n',
  "scripts/lib/smoke-run.ts": "export function run(folder: string): string {\n  return folder;\n}\n",
  "scripts/smoke-references/quarry.json": "{}",
  "kernels/Cargo.toml": '[package]\nname = "kernels"\n',
  "kernels/src/lib.rs": "pub fn flood() {}\n",
  ".github/workflows/check.yml": "name: check\n",
  "NOTES.md": "Notes.\n",
};

const SCENES = [
  { name: "quarry", script: "scenes/quarry.py" },
  { name: "dusk", script: "scenes/dusk.py" },
];

function sourceOf(files: Record<string, string>): Source {
  return { files: Object.keys(files).sort(), read: (file) => files[file] };
}

function repo(head: Record<string, string> = FILES, base: Record<string, string> = head): Repo {
  const source = sourceOf(head);
  return { source, graph: buildGraph(source), base: (file) => base[file], baseSource: () => sourceOf(base), scenes: SCENES };
}

function modified(file: string, ...lines: number[]): Change {
  return { file, status: "M", baseLines: lines, headLines: lines };
}

function select(changes: Change[], target: Repo = repo()): { tests: string[]; scenes: string[]; everything: boolean; reasons: string } {
  const selection = selectAffected(changes, target);
  return { tests: [...selection.vitest, ...selection.bridge], scenes: selection.scenes, everything: selection.everything, reasons: selection.reasons.join("\n") };
}

describe("an affected selection for a branch", () => {
  it("selects a pack's tests and the tests of the packs built on it, and nothing of an unrelated pack", () => {
    const { tests, scenes, everything } = select([modified(`${PACKS}/stone/shape.py`, 2)]);
    expect(everything).toBe(false);
    expect(tests).toEqual(expect.arrayContaining(["bridge/tests/test_stone.py", "bridge/tests/test_garden.py", "test/carve.test.ts"]));
    expect(tests).not.toContain("bridge/tests/test_sky.py");
    expect(scenes).toEqual(["quarry"]);
  });

  it("follows a module that hands a command name to a pack's own dispatcher", () => {
    const { tests } = select([modified(`${PACKS}/stone/commands/carve.py`, 7)]);
    expect(tests).toContain("bridge/tests/test_paving.py");
    expect(tests).not.toContain("bridge/tests/test_sky.py");
  });

  it("selects everything for a change to the core or to a hook contribution", () => {
    for (const file of [`${CORE}/ground.py`, `${CORE}/hooks.py`, `${PACKS}/garden/garden_hooks.py`]) {
      const { everything, tests, scenes } = select([modified(file, 2)]);
      expect(everything, file).toBe(true);
      expect(tests, file).toContain("bridge/tests/test_sky.py");
      expect(scenes, file).toEqual(["quarry", "dusk"]);
    }
  });

  it("selects everything for the workflow, the kernels, a file type it does not know and a module loaded by a computed name", () => {
    const files = { ...FILES, "src/loader.ts": "export async function load(name: string): Promise<unknown> {\n  return import(name);\n}\n", "assets/table.bin": "" };
    for (const file of [".github/workflows/check.yml", "kernels/src/lib.rs", "assets/table.bin", "src/loader.ts"]) expect(select([modified(file, 1)], repo(files)).everything, file).toBe(true);
  });

  it("takes a whole group for a test helper of that group, and leaves the other groups to the graph", () => {
    const vitestHelper = selectAffected([modified("test/ask-helper.ts", 2)], repo());
    expect(vitestHelper.whole.vitest).toContain("a vitest helper");
    expect(vitestHelper.whole.bridge).toBeUndefined();
    expect(vitestHelper.scenes).toEqual([]);
    const bridgeHelper = selectAffected([modified("bridge/tests/calls.py", 2)], repo());
    expect(bridgeHelper.bridge).toEqual(["bridge/tests/test_garden.py", "bridge/tests/test_paving.py", "bridge/tests/test_sky.py", "bridge/tests/test_stone.py"]);
    expect(bridgeHelper.whole.vitest).toBeUndefined();
  });

  it("selects the tests and scenes that named a deleted module, found in the base tree", () => {
    const head = Object.fromEntries(Object.entries(FILES).filter(([file]) => file !== `${PACKS}/stone/shape.py`));
    const { tests, scenes, everything, reasons } = select([{ file: `${PACKS}/stone/shape.py`, status: "D", baseLines: [], headLines: [] }], repo(head, FILES));
    expect(everything).toBe(false);
    expect(tests).toEqual(expect.arrayContaining(["bridge/tests/test_stone.py", "bridge/tests/test_garden.py"]));
    expect(tests).not.toContain("bridge/tests/test_sky.py");
    expect(scenes).toEqual(["quarry"]);
    expect(reasons).toContain("deleted");
  });

  it("selects everything for a deleted module when the base tree is not at hand", () => {
    const { baseSource: _, ...target } = repo();
    expect(select([{ file: `${PACKS}/stone/shape.py`, status: "D", baseLines: [], headLines: [] }], target).everything).toBe(true);
  });
});

describe("the smoke scenes of a branch", () => {
  const graph = repo().graph;

  it("are selected exactly when one of their derived dependencies changed", () => {
    const quarry = sceneDependencies(graph, "scenes/quarry.py");
    const dusk = sceneDependencies(graph, "scenes/dusk.py");
    const bodyLines: [string, number][] = [[`${PACKS}/stone/shape.py`, 2], [`${PACKS}/stone/commands/carve.py`, 7], [`${PACKS}/sky/commands/sky.py`, 6], [`${PACKS}/garden/paving.py`, 5], ["scenes/quarry.py", 5], ["scenes/dusk.py", 5], ["src/clock.ts", 2], ["NOTES.md", 1]];
    for (const [file, line] of bodyLines) {
      const expected = SCENES.filter((scene) => (scene.name === "quarry" ? quarry : dusk).has(file)).map((scene) => scene.name);
      expect(select([modified(file, line)]).scenes, file).toEqual(expected);
    }
    expect(quarry.has(`${PACKS}/stone/shape.py`)).toBe(true);
    expect(dusk.has(`${PACKS}/stone/shape.py`)).toBe(false);
  });

  it("are all rendered for the render pack, a module the scenes share, the smoke tooling and the references, without taking the test groups", () => {
    for (const file of [`${PACKS}/render/commands/final.py`, "scenes/kit.py", "scripts/lib/smoke-run.ts", "scripts/smoke-references/quarry.json"]) {
      const selection = selectAffected([modified(file, 2)], repo());
      expect(selection.scenes, file).toEqual(["quarry", "dusk"]);
      expect(selection.whole.bridge, file).toBeUndefined();
    }
  });

  it("name the commands a scene ran that its derived dependencies do not cover", () => {
    expect(undeclaredCommands(graph, "scenes/quarry.py", ["carve", "render_final"])).toEqual([]);
    expect(undeclaredCommands(graph, "scenes/quarry.py", ["set_sky", "carve", "no_such"])).toEqual([
      { command: "no_such", module: undefined },
      { command: "set_sky", module: `${PACKS}/sky/commands/sky.py` },
    ]);
  });
});

describe("the Blender test files", () => {
  it("are those that call useBlenderSlot or import the slot setup, not those whose strings only mention them", () => {
    const files: Record<string, string> = {
      "test/a.test.ts": 'import { useBlenderSlot } from "./setup/slot.js";\n\nuseBlenderSlot();\n',
      "test/b.test.ts": 'import { takeSlot } from "./setup/slot.js";\n\ntakeSlot();\n',
      "test/c.test.ts": 'const fixture = { "test/x.test.ts": \'import { useBlenderSlot } from "./setup/slot.js";\\nuseBlenderSlot();\' };\n',
    };
    const source = sourceOf(files);
    expect(withIndirectBlender(discoverTests(source), source.read).blender).toEqual(["test/a.test.ts", "test/b.test.ts"]);
  });
});
