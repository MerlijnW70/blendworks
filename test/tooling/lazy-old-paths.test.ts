import { spawnSync } from "node:child_process";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const ROOT = resolve(import.meta.dirname, "..", "..");
const PYTHON = process.env["PYTHON"] ?? (process.platform === "win32" ? "python" : "python3");

function runPython(body: string): string {
  const preamble = [
    "import importlib, importlib.util, os, pickle, sys, types",
    "sys.path.insert(0, os.path.join(os.getcwd(), 'bridge'))",
    "bpy = types.ModuleType('bpy')",
    "class _Types:\n    def __getattr__(self, name): return type(name, (), {})",
    "bpy.types = _Types()",
    "sys.modules['bpy'] = bpy",
    "sys.modules['bmesh'] = types.ModuleType('bmesh')",
    "mathutils = types.ModuleType('mathutils')",
    "for attr in ('Vector', 'Matrix', 'Euler', 'Quaternion'): setattr(mathutils, attr, type(attr, (), {}))",
    "sys.modules['mathutils'] = mathutils",
    "try:\n    import numpy\nexcept ModuleNotFoundError:\n    numpy = types.ModuleType('numpy')\n    class _DType:\n        def __init__(self, name, itemsize=8): self.name, self.itemsize = name, itemsize\n        def __hash__(self): return hash(self.name)\n        def __eq__(self, other): return isinstance(other, _DType) and self.name == other.name\n        def __call__(self, value=0): return value\n    for _n, _s in (('float64', 8), ('float32', 4), ('int32', 4), ('int64', 8), ('uint64', 8)): setattr(numpy, _n, _DType(_n, _s))\n    numpy.bool_, numpy.ndarray = bool, list\n    numpy.dtype = lambda value: value if isinstance(value, _DType) else _DType(str(value))\n    numpy.array = lambda value, dtype=None: list(value) if hasattr(value, '__iter__') else [value]\n    numpy.asarray = numpy.array\n    sys.modules['numpy'] = numpy",
    "from blendworks_bridge.core import commands",
  ].join("\n");
  const result = spawnSync(PYTHON, ["-c", `${preamble}\n${body}`], {
    cwd: ROOT,
    encoding: "utf8",
  });
  if (result.status !== 0) {
    throw new Error(`python exited with ${String(result.status)}:\n${result.stderr}\n${result.stdout}`);
  }
  return result.stdout.trim();
}

describe("lazy legacy module alias resolution", () => {
  it("registers aliases lazily without eagerly importing aliased or target modules", () => {
    const out = runPython(`
commands.alias_old_paths({"terrain", "rocks", "trees"})
aliased = [
    "blendworks_bridge.edge_order",
    "blendworks_bridge.portable_math",
    "blendworks_bridge.abrasion",
    "blendworks_bridge.commands",
    "blendworks_bridge.commands.erode",
    "blendworks_bridge.packs.vegetation.commands.trees",
]
targets = [
    "blendworks_bridge.core.edge_order",
    "blendworks_bridge.core.portable_math",
    "blendworks_bridge.packs.rocks.abrasion",
    "blendworks_bridge.packs.terrain.commands.erode",
    "blendworks_bridge.packs.trees.commands.trees",
]
for name in aliased + targets:
    assert name not in sys.modules, f"eagerly imported: {name}"
spec = importlib.util.find_spec("blendworks_bridge.edge_order")
assert spec is not None and spec.name == "blendworks_bridge.edge_order"
assert "blendworks_bridge.core.edge_order" not in sys.modules
print("ok")
`);
    expect(out).toBe("ok");
  });

  it("preserves exact module identity and target __spec__ in both import orders", () => {
    const out = runPython(`
commands.alias_old_paths(set())
first_old = importlib.import_module("blendworks_bridge.edge_order")
first_new = importlib.import_module("blendworks_bridge.core.edge_order")
assert first_old is first_new
assert sys.modules["blendworks_bridge.edge_order"] is first_new
assert first_new.__spec__.name == "blendworks_bridge.core.edge_order"

second_new = importlib.import_module("blendworks_bridge.core.portable_math")
second_old = importlib.import_module("blendworks_bridge.portable_math")
assert second_old is second_new
assert sys.modules["blendworks_bridge.portable_math"] is second_new
assert second_new.__spec__.name == "blendworks_bridge.core.portable_math"

from blendworks_bridge.workspace import Workspace as AliasWorkspace
from blendworks_bridge.core.workspace import Workspace as CoreWorkspace
assert AliasWorkspace is CoreWorkspace
print("ok")
`);
    expect(out).toBe("ok");
  });

  it("resolves package and submodule aliases before PathFinder", () => {
    const out = runPython(`
commands.alias_old_paths({"terrain"})
alias_pkg = importlib.import_module("blendworks_bridge.commands")
assert alias_pkg is commands
assert commands.__spec__.name == "blendworks_bridge.core.commands"

alias_erode = importlib.import_module("blendworks_bridge.commands.erode")
real_erode = importlib.import_module("blendworks_bridge.packs.terrain.commands.erode")
assert alias_erode is real_erode
assert sys.modules["blendworks_bridge.commands.erode"] is real_erode
assert real_erode.__spec__.name == "blendworks_bridge.packs.terrain.commands.erode"

from blendworks_bridge.commands import erode as imported_erode
assert imported_erode is real_erode

alias_files = importlib.import_module("blendworks_bridge.commands.files")
real_files = importlib.import_module("blendworks_bridge.core.commands.files")
assert alias_files is real_files
assert sys.modules["blendworks_bridge.commands.files"] is real_files
print("ok")
`);
    expect(out).toBe("ok");
  });

  it("synthesizes missing parent packages without shadowing real on-disk packages", () => {
    const out = runPython(`
commands.alias_old_paths({"rocks", "trees", "modelling"})
alias_trees = importlib.import_module("blendworks_bridge.packs.vegetation.commands.trees")
real_trees = importlib.import_module("blendworks_bridge.packs.trees.commands.trees")
assert alias_trees is real_trees
assert list(sys.modules["blendworks_bridge.packs.vegetation"].__path__) == []
assert sys.modules["blendworks_bridge.packs.vegetation"].__spec__ is not None

alias_abrasion = importlib.import_module("blendworks_bridge.packs.modelling.abrasion")
real_abrasion = importlib.import_module("blendworks_bridge.packs.rocks.abrasion")
assert alias_abrasion is real_abrasion
modelling_pkg = importlib.import_module("blendworks_bridge.packs.modelling")
assert modelling_pkg.__file__ and modelling_pkg.__file__.replace("\\\\", "/").endswith("packs/modelling/__init__.py")
real_paths = importlib.import_module("blendworks_bridge.packs.modelling.paths")
assert real_paths.__name__ == "blendworks_bridge.packs.modelling.paths"

for missing in ("blendworks_bridge.not_a_real_module", "blendworks_bridge.packs.vegetation.not_a_module"):
    try:
        importlib.import_module(missing)
    except ModuleNotFoundError:
        pass
    else:
        raise AssertionError(f"expected ModuleNotFoundError for {missing}")
print("ok")
`);
    expect(out).toBe("ok");
  });

  it("filters pack aliases by loaded set and replaces the single finder idempotently", () => {
    const out = runPython(`
base_len = len(sys.meta_path)
commands.alias_old_paths(set())
assert len(sys.meta_path) == base_len + 1
first_finder = sys.meta_path[0]
assert importlib.import_module("blendworks_bridge.edge_order") is importlib.import_module("blendworks_bridge.core.edge_order")
try:
    importlib.import_module("blendworks_bridge.abrasion")
except ModuleNotFoundError:
    pass
else:
    raise AssertionError("unloaded pack alias should not resolve")

commands.alias_old_paths({"rocks"})
assert len(sys.meta_path) == base_len + 1
assert sys.meta_path[0] is not first_finder
assert importlib.import_module("blendworks_bridge.abrasion") is importlib.import_module("blendworks_bridge.packs.rocks.abrasion")

commands.alias_old_paths({"terrain"})
assert len(sys.meta_path) == base_len + 1
try:
    importlib.import_module("blendworks_bridge.fragments")
except ModuleNotFoundError:
    pass
else:
    raise AssertionError("replaced finder should no longer expose rocks aliases")
assert importlib.import_module("blendworks_bridge.commands.erode") is importlib.import_module("blendworks_bridge.packs.terrain.commands.erode")
print("ok")
`);
    expect(out).toBe("ok");
  });

  it("supports pickle.loads of legacy module paths", () => {
    const out = runPython(`
commands.alias_old_paths(set())
assert "blendworks_bridge.workspace" not in sys.modules
fixture = os.path.join(os.getcwd(), "bridge", "tests", "fixtures", "autosave_flat_layout", "workspace.pickle")
with open(fixture, "rb") as handle:
    raw = handle.read()
loaded = pickle.loads(raw)
from blendworks_bridge.core.workspace import Workspace
assert isinstance(loaded, Workspace) and loaded.root == "/workspace"
assert sys.modules["blendworks_bridge.workspace"] is importlib.import_module("blendworks_bridge.core.workspace")
print("ok")
`);
    expect(out).toBe("ok");
  });

  it("exposes finder.create_module directly for aliased and parent specs", () => {
    const out = runPython(`
commands.alias_old_paths({"trees"})
finder = sys.meta_path[0]
spec = finder.find_spec("blendworks_bridge.edge_order", None)
assert spec is not None
module = finder.create_module(spec)
target = importlib.import_module("blendworks_bridge.core.edge_order")
assert module is target
assert spec.loader_state is target.__spec__
assert sys.modules["blendworks_bridge.core.edge_order"] is target
assert importlib.import_module("blendworks_bridge.edge_order") is target
assert sys.modules["blendworks_bridge.edge_order"] is target
parent_spec = finder.find_spec("blendworks_bridge.packs.vegetation", None)
assert parent_spec is not None
assert finder.create_module(parent_spec) is None
print("ok")
`);
    expect(out).toBe("ok");
  });
});
