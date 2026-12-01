import { describe, expect, it } from "vitest";
import { type Change, type Repo, selectAffected } from "../../scripts/lib/affected.js";
import { buildGraph, pythonResolver, type Source } from "../../scripts/lib/dep-graph.js";
import { dropLambdas, executedReferences } from "../../scripts/lib/import-time.js";
import { importTimeKeys, pythonShape } from "../../scripts/lib/python-shape.js";

const BRIDGE = "bridge/blendworks_bridge";
const CORE = `${BRIDGE}/core`;
const PACKS = `${BRIDGE}/packs`;

const FILES: Record<string, string> = {
  [`${CORE}/__init__.py`]: "from .handler import Handler\n",
  [`${CORE}/handler.py`]: "from . import commands, hooks\n\n\nclass Handler:\n    def handle(self, request):\n        for step in hooks.AFTER.contributions():\n            step(request)\n        return request\n",
  [`${CORE}/registry.py`]: "COMMANDS = {}\n\n\ndef command(name, plan=None):\n    def register(run):\n        COMMANDS[name] = run\n        return run\n    return register\n",
  [`${CORE}/commands/__init__.py`]: "def load():\n    return None\n",
  [`${CORE}/hooks.py`]: "class Hook:\n    def add(self, order, item):\n        return item\n\n    def contributions(self):\n        return []\n\n\nAFTER = Hook()\n",
  [`${PACKS}/stone/pack.toml`]: 'id = "stone"\nrequires = []\ncommands = ["carve", "polish"]\n',
  [`${PACKS}/stone/grain.py`]: "def coarse(size):\n    return size * 3\n\n\ndef fine(size):\n    return size / 3\n",
  [`${PACKS}/stone/finish.py`]: "from . import grain\n\n\ndef rough(size):\n    return grain.coarse(size)\n\n\ndef smooth(size):\n    return grain.fine(size)\n\n\nTABLE = {\"rough\": rough}\n",
  [`${PACKS}/stone/commands/carve.py`]: 'from ..finish import rough\nfrom ....core.registry import command\n\n\n@command("carve", plan=lambda args: rough(args))\ndef carve(args):\n    return rough(args["size"])\n',
  [`${PACKS}/stone/commands/polish.py`]: 'from ..finish import smooth\nfrom ....core.registry import command\n\n\n@command("polish")\ndef polish(args):\n    return smooth(args["size"])\n',
  [`${PACKS}/glow/pack.toml`]: 'id = "glow"\nrequires = []\nhooks = ["contributions"]\ncommands = []\n',
  [`${PACKS}/glow/contributions.py`]: "from ...core import hooks\nfrom . import halo, rim\n\n\ndef after(request):\n    return halo.shine(request)\n\n\ndef unused(request):\n    return rim.edge(request)\n\n\nhooks.AFTER.add(10, after)\n",
  [`${PACKS}/glow/halo.py`]: "def shine(request):\n    return request\n",
  [`${PACKS}/glow/rim.py`]: "def edge(request):\n    return request\n",
  "bridge/tests/harness.py": "from blendworks_bridge.core import Handler\n",
  "bridge/tests/test_carve.py": 'from harness import Handler\n\nHandler()\nbridge_call = ("carve", {"size": 1})\n',
  "bridge/tests/test_polish.py": 'from harness import Handler\n\nHandler()\nbridge_call = ("polish", {"size": 1})\n',
};

function repo(files: Record<string, string> = FILES): Repo {
  const source: Source = { files: Object.keys(files).sort(), read: (file) => files[file] };
  return { source, graph: buildGraph(source), base: (file) => files[file], baseSource: () => source, scenes: [] };
}

function bridgeTests(file: string, line: number): string[] {
  const change: Change = { file, status: "M", baseLines: [line], headLines: [line] };
  return selectAffected([change], repo()).bridge;
}

describe("code that runs while modules load", () => {
  it("counts calls, call arguments and decorators, and not the values of tables, containers, registries or lambda bodies", () => {
    expect(executedReferences("BUILDERS = dict(ITEMS, curtain=curtain)")).toEqual(["dict"]);
    expect(executedReferences('PLANNERS = {"crate": crate, "stool": make_stool()}')).toEqual(["make_stool"]);
    expect(executedReferences("hooks.AFTER.add(10, after)")).toEqual(["hooks.AFTER.add"]);
    expect(executedReferences("sorted(items, key=weight)")).toEqual(["sorted", "items", "key", "weight"]);
    expect(executedReferences(dropLambdas('@command("carve", plan=lambda args, state: rough(args, state), slow=True)'))).toEqual(["command"]);
  });

  it("marks a function stored in a table as not run at import, and the methods of a class built at import as run", () => {
    const text = "class Store:\n    def fill(self):\n        return 1\n\n\ndef stored():\n    return 2\n\n\nTABLE = {\"a\": stored}\nSTORE = Store()\n";
    const file = `${PACKS}/stone/store.py`;
    const keys = importTimeKeys(new Map([[file, { shape: pythonShape(text), text }]]), pythonResolver([file]));
    expect(keys.has(`${file}:stored`)).toBe(false);
    expect(keys.has(`${file}:Store.fill`)).toBe(true);
  });
});

describe("the symbols a change reaches", () => {
  it("follow the functions that call the changed one, not every user of the module that holds it", () => {
    expect(bridgeTests(`${PACKS}/stone/grain.py`, 2)).toContain("bridge/tests/test_carve.py");
    expect(bridgeTests(`${PACKS}/stone/grain.py`, 2)).not.toContain("bridge/tests/test_polish.py");
    expect(bridgeTests(`${PACKS}/stone/grain.py`, 6)).toContain("bridge/tests/test_polish.py");
    expect(bridgeTests(`${PACKS}/stone/grain.py`, 6)).not.toContain("bridge/tests/test_carve.py");
  });

  it("reach every user of the handler when the hook callable runs the changed code, and not for a module the hook file only imports", () => {
    expect(bridgeTests(`${PACKS}/glow/halo.py`, 2)).toEqual(expect.arrayContaining(["bridge/tests/test_carve.py", "bridge/tests/test_polish.py"]));
    expect(bridgeTests(`${PACKS}/glow/rim.py`, 2)).toEqual([]);
  });
});
