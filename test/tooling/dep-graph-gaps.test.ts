import { describe, expect, it } from "vitest";
import { type Change, type Repo, selectAffected } from "../../scripts/lib/affected.js";
import { buildGraph, type Source } from "../../scripts/lib/dep-graph.js";

const BRIDGE = "bridge/blendworks_bridge";
const PACKS = `${BRIDGE}/packs`;

const FILES: Record<string, string> = {
  "package.json": "{}",
  [`${BRIDGE}/core/__init__.py`]: "from .handler import Handler\n",
  [`${BRIDGE}/core/handler.py`]: "from . import commands\n\n\nclass Handler:\n    def handle(self, request):\n        return request\n",
  [`${BRIDGE}/core/registry.py`]: "COMMANDS = {}\n\n\ndef command(name):\n    def register(run):\n        COMMANDS[name] = run\n        return run\n    return register\n",
  [`${BRIDGE}/core/commands/__init__.py`]: "def load():\n    return None\n",
  [`${PACKS}/shape/pack.toml`]: 'id = "shape"\nrequires = []\ncommands = ["move", "unfold"]\n',
  [`${PACKS}/shape/commands/move.py`]: 'from ....core.registry import command\n\n\n@command(\n    "move",\n)\ndef move(args):\n    return args\n\n\nSTEP = 1\n',
  [`${PACKS}/shape/commands/unfold.py`]: 'from ....core.registry import command\n\n\n@command("unfold")\ndef unfold(args):\n    return args\n',
  "bench/replay/driver.py": "import scene\n\n\ndef build(bench):\n    return scene.make(bench)\n",
  "bench/replay/reference/scene.py": 'def make(bench):\n    return bench.cmd("unfold", name="a")\n',
  "bridge/tests/harness.py": "from blendworks_bridge.core import Handler\n",
  "bridge/tests/test_bench.py": 'import os\nimport sys\n\nHERE = os.path.dirname(os.path.abspath(__file__))\nBENCH = os.path.join(HERE, "..", "..", "bench", "replay")\nsys.path.insert(0, os.path.join(BENCH, "reference"))\nsys.path.insert(0, BENCH)\n\nfrom driver import build\n\nbuild(None)\n',
  "bridge/tests/fixtures/journal/journal-1.jsonl": '{"cmd":"move","args":{}}\n',
  "bridge/tests/test_recover.py": 'import os\n\nFIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "journal")\n\n\ndef test_recover():\n    return FIXTURE\n',
  "test/setup/load_probe.py": "import os\nimport sys\n\nsys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), \"bridge\"))\n\nfrom blendworks_bridge.core import Handler\n\nHandler()\n",
  "test/load.test.ts": 'import { resolve } from "node:path";\nimport { useBlenderSlot } from "./setup/slot.js";\n\nuseBlenderSlot();\nconst probe = resolve("test", "setup", "load_probe.py");\n',
  "test/setup/slot.ts": "export function useBlenderSlot(): void {}\n",
  "test/runner.test.ts": 'import { useBlenderSlot } from "./setup/slot.js";\n\nuseBlenderSlot();\nconst batch = ["test_bench", "test_recover"];\n',
};

function repo(): Repo {
  const source: Source = { files: Object.keys(FILES).sort(), read: (file) => FILES[file] };
  return { source, graph: buildGraph(source), base: (file) => FILES[file], baseSource: () => source, scenes: [] };
}

function selected(file: string, line: number): string[] {
  const change: Change = { file, status: "M", baseLines: [line], headLines: [line] };
  const selection = selectAffected([change], repo());
  return [...selection.vitest, ...selection.bridge];
}

describe("dependencies the graph used to miss", () => {
  it("links a test that runs bridge test files by their names without the extension", () => {
    expect(selected(`${PACKS}/shape/commands/unfold.py`, 6)).toContain("test/runner.test.ts");
  });

  it("resolves a module imported by a name another module put on sys.path", () => {
    expect(selected(`${PACKS}/shape/commands/unfold.py`, 6)).toContain("bridge/tests/test_bench.py");
  });

  it("reads the commands a journal fixture in JSON lines replays", () => {
    expect(selected(`${PACKS}/shape/commands/move.py`, 8)).toContain("bridge/tests/test_recover.py");
  });

  it("follows a Blender script of the vitest harness to the test that runs it when a module-level line changes", () => {
    expect(selected(`${PACKS}/shape/commands/move.py`, 11)).toContain("test/load.test.ts");
  });
});
