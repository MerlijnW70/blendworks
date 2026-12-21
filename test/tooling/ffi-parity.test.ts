import { spawnSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { repoRoot } from "../../scripts/lib/paths.js";

const FFI_DIR = join(repoRoot, "kernels", "src", "ffi");
const PYTHON = process.env["PYTHON"] ?? (process.platform === "win32" ? "python" : "python3");
const PACK_NATIVE_FILES = [
  "bridge/blendworks_bridge/packs/cad/cad_native.py",
  "bridge/blendworks_bridge/packs/glass/glass_native.py",
  "bridge/blendworks_bridge/packs/measure/measure_native.py",
  "bridge/blendworks_bridge/packs/modelling/mesh_laws.py",
  "bridge/blendworks_bridge/packs/organic/organic_native.py",
  "bridge/blendworks_bridge/packs/render/camera_rays.py",
  "bridge/blendworks_bridge/packs/segment/segment_native.py",
  "bridge/blendworks_bridge/packs/terrain/terrain_kernels.py",
  "bridge/blendworks_bridge/packs/textiles/cloth_native.py",
];

function countRustParams(raw: string): number {
  const trimmed = raw.trim();
  if (trimmed === "") return 0;
  let depth = 0;
  let count = 1;
  for (const ch of trimmed) {
    if (ch === "(" || ch === "[" || ch === "<") depth++;
    else if (ch === ")" || ch === "]" || ch === ">") depth--;
    else if (ch === "," && depth === 0) count++;
  }
  return trimmed.endsWith(",") ? count - 1 : count;
}

function rustFfiExports(): Map<string, number> {
  const exports = new Map<string, number>();
  for (const file of readdirSync(FFI_DIR).filter((name) => name.endsWith(".rs")).sort()) {
    const text = readFileSync(join(FFI_DIR, file), "utf8");
    for (const match of text.matchAll(/pub\s+(?:unsafe\s+)?extern\s+"C"\s+fn\s+(bw_[a-zA-Z0-9_]+)\s*\(([^)]*)\)/gs)) {
      exports.set(match[1]!, countRustParams(match[2]!));
    }
  }
  return exports;
}

function runPython(code: string): string {
  const result = spawnSync(PYTHON, ["-c", code], { cwd: repoRoot, encoding: "utf8", maxBuffer: 8 * 1024 * 1024 });
  if (result.status !== 0) throw new Error(`python exited with ${result.status}:\n${result.stdout}\n${result.stderr}`);
  return result.stdout.trim();
}

function pythonFfiBindings(): Map<string, number> {
  const filesJson = JSON.stringify(["bridge/blendworks_bridge/core/kernel_loader.py", ...PACK_NATIVE_FILES]);
  const script = `
import ast, json
def list_len(node):
    if isinstance(node, (ast.List, ast.Tuple)):
        return len(node.elts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return list_len(node.left) + list_len(node.right)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        if isinstance(node.right, ast.Constant) and isinstance(node.right.value, int):
            return list_len(node.left) * node.right.value
        if isinstance(node.left, ast.Constant) and isinstance(node.left.value, int):
            return list_len(node.right) * node.left.value
    raise ValueError(ast.dump(node))
bindings = {}
for path in ${filesJson}:
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    consts = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                consts[name] = node.value.value
            elif name in ("SIGNATURES", "PACK_SIGNATURES") and isinstance(node.value, ast.Dict):
                for key, val in zip(node.value.keys, node.value.values):
                    bindings[key.value] = list_len(val)
            elif name == "SIGNATURE":
                bindings[consts.get("FUNCTION") or consts.get("BLOW_FUNCTION") or consts.get("STEP_FUNCTION")] = list_len(node.value)
for path in ("bridge/blendworks_bridge/core/kernel_loader.py", "bridge/judge/judge_native.py"):
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                pairs = list(zip(target.elts, node.value.elts)) if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) else [(target, node.value)]
                for sub_t, sub_v in pairs:
                    if isinstance(sub_t, ast.Attribute) and sub_t.attr == "argtypes" and isinstance(sub_t.value, ast.Attribute) and sub_t.value.attr.startswith("bw_"):
                        bindings[sub_t.value.attr] = list_len(sub_v)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "bw_abi_version":
            bindings["bw_abi_version"] = len(node.args)
print(json.dumps(bindings))
`;
  return new Map(Object.entries(JSON.parse(runPython(script)) as Record<string, number>));
}

describe("Rust-Python FFI ABI parity", () => {
  it("binds every Rust extern C bw_* export with the exact matching parameter count", () => {
    const rust = rustFfiExports();
    const py = pythonFfiBindings();
    expect(rust.size).toBeGreaterThanOrEqual(45);
    expect([...py.keys()].filter((name) => !rust.has(name)).sort()).toEqual([]);
    expect([...rust.keys()].filter((name) => !py.has(name)).sort()).toEqual([]);
    const mismatches = [...py.entries()].filter(([name, count]) => rust.get(name) !== count).map(([name, count]) => `${name}: rust=${rust.get(name)} python=${count}`);
    expect(mismatches).toEqual([]);
  });

  it("centralizes pack symbol binding through Core.bind without direct core.functions mutation", () => {
    for (const rel of PACK_NATIVE_FILES) {
      const text = readFileSync(join(repoRoot, rel), "utf8");
      expect(text, rel).toContain(".bind(");
      expect(text, rel).not.toMatch(/\.functions\s*\[/);
      expect(text, rel).not.toMatch(/getattr\s*\([^)]*\.handle/);
    }
  });

  it("keeps ABI_VERSION identical across Rust, kernel_loader.py, and judge_native.py", () => {
    const rustVersion = Number(readFileSync(join(FFI_DIR, "mod.rs"), "utf8").match(/pub const ABI_VERSION:\s*u32\s*=\s*(\d+);/)?.[1]);
    const loaderVersion = Number(readFileSync(join(repoRoot, "bridge", "blendworks_bridge", "core", "kernel_loader.py"), "utf8").match(/^ABI_VERSION\s*=\s*(\d+)$/m)?.[1]);
    const judgeVersion = Number(readFileSync(join(repoRoot, "bridge", "judge", "judge_native.py"), "utf8").match(/^ABI_VERSION\s*=\s*(\d+)$/m)?.[1]);
    expect(rustVersion).toBeGreaterThan(0);
    expect(loaderVersion).toBe(rustVersion);
    expect(judgeVersion).toBe(rustVersion);
  });

  it("exercises Core.bind caching, argtypes/restype, missing-symbol safety, and all pack wrappers in Python", () => {
    const script = `
import ctypes, importlib, sys, types
sys.path.insert(0, "bridge")
bpy_stub, mathutils_stub, bvhtree_stub = types.ModuleType("bpy"), types.ModuleType("mathutils"), types.ModuleType("mathutils.bvhtree")
bvhtree_stub.BVHTree, mathutils_stub.Vector, mathutils_stub.Matrix, mathutils_stub.bvhtree = object, lambda *a: a, lambda *a: a, bvhtree_stub
sys.modules.update({"bpy": bpy_stub, "mathutils": mathutils_stub, "mathutils.bvhtree": bvhtree_stub})
for pkg, rel in (("blendworks_bridge", "bridge/blendworks_bridge"), ("blendworks_bridge.core", "bridge/blendworks_bridge/core"), ("blendworks_bridge.packs", "bridge/blendworks_bridge/packs")):
    m = types.ModuleType(pkg)
    m.__path__ = [rel]
    sys.modules[pkg] = m
try:
    import numpy
except ModuleNotFoundError:
    numpy = types.ModuleType("numpy")
    class _DType:
        def __init__(self, name, itemsize=8):
            self.name, self.itemsize = name, itemsize
        def __hash__(self):
            return hash(self.name)
        def __eq__(self, other):
            return isinstance(other, _DType) and self.name == other.name
        def __call__(self, value=0):
            return value
    for _name, _size in (("float64", 8), ("float32", 4), ("int32", 4), ("int64", 8), ("uint64", 8)):
        setattr(numpy, _name, _DType(_name, _size))
    numpy.bool_, numpy.ndarray = bool, list
    numpy.dtype = lambda value: value if isinstance(value, _DType) else _DType(str(value))
    numpy.array = lambda value, dtype=None: list(value) if hasattr(value, "__iter__") else [value]
    numpy.asarray = numpy.array
    sys.modules["numpy"] = numpy
kernel_loader = importlib.import_module("blendworks_bridge.core.kernel_loader")
err = kernel_loader.NativeError(1, "bad input")
assert err.code == 1 and err.detail == "bad input"
class FakeFn:
    def __init__(self, name):
        self.name, self.argtypes, self.restype = name, None, None
class FakeHandle:
    def __init__(self, symbols):
        object.__setattr__(self, "_symbols", {name: FakeFn(name) for name in symbols})
        object.__setattr__(self, "lookups", {})
    def __getattr__(self, name):
        lookups = object.__getattribute__(self, "lookups")
        lookups[name] = lookups.get(name, 0) + 1
        symbols = object.__getattribute__(self, "_symbols")
        if name not in symbols:
            raise AttributeError(name)
        return symbols[name]
base_symbols = list(kernel_loader.SIGNATURES.keys()) + ["bw_last_error", "bw_custom_a", "bw_custom_b"]
handle = FakeHandle(base_symbols)
core = kernel_loader.Core(handle, "fake.dll")
assert core.handle is handle and core.path == "fake.dll"
assert handle.bw_last_error.argtypes == [ctypes.c_char_p, ctypes.c_uint64] and handle.bw_last_error.restype == ctypes.c_uint64
for name, sig in kernel_loader.SIGNATURES.items():
    assert core.functions[name].argtypes == sig and core.functions[name].restype == ctypes.c_int32
fn1 = core.bind("bw_custom_a", [ctypes.c_int64, ctypes.c_double])
assert fn1 is core.functions["bw_custom_a"] and fn1.argtypes == [ctypes.c_int64, ctypes.c_double] and fn1.restype == ctypes.c_int32 and handle.lookups["bw_custom_a"] == 1
fn2 = core.bind("bw_custom_a", [ctypes.c_int32], ctypes.c_uint64)
assert fn2 is fn1 and fn2.argtypes == [ctypes.c_int64, ctypes.c_double] and fn2.restype == ctypes.c_int32 and handle.lookups["bw_custom_a"] == 1
fn_u64 = core.bind("bw_custom_b", [ctypes.c_char_p], ctypes.c_uint64)
assert fn_u64.argtypes == [ctypes.c_char_p] and fn_u64.restype == ctypes.c_uint64
try:
    core.bind("bw_missing_symbol", [ctypes.c_int64])
    raise AssertionError("expected AttributeError")
except AttributeError:
    pass
assert "bw_missing_symbol" not in core.functions
pack_specs = [
    ("blendworks_bridge.packs.cad.cad_native", ["bw_cad_pairs"]),
    ("blendworks_bridge.packs.glass.glass_native", ["bw_glass_blow"]),
    ("blendworks_bridge.packs.measure.measure_native", ["bw_grid_cut", "bw_label_regions", "bw_distance_field", "bw_fill_triangles"]),
    ("blendworks_bridge.packs.modelling.mesh_laws", ["bw_mesh_laws"]),
    ("blendworks_bridge.packs.organic.organic_native", ["bw_organic_envelope", "bw_organic_finish", "bw_organic_mesh"]),
    ("blendworks_bridge.packs.render.camera_rays", ["bw_scene_open", "bw_scene_rays", "bw_scene_close"]),
    ("blendworks_bridge.packs.segment.segment_native", ["bw_label_regions", "bw_iso_outline", "bw_edge_refine"]),
    ("blendworks_bridge.packs.terrain.terrain_kernels", ["bw_avalanche", "bw_run_blocks", "bw_dunes", "bw_shallow_ice"]),
    ("blendworks_bridge.packs.textiles.cloth_native", ["bw_cloth_step"]),
]
all_pack_syms = sorted({sym for _, syms in pack_specs for sym in syms})
full_core = kernel_loader.Core(FakeHandle(base_symbols + all_pack_syms), "full.dll")
empty_core = kernel_loader.Core(FakeHandle(base_symbols), "empty.dll")
orig_kernels, orig_require = kernel_loader.kernels, kernel_loader.require
try:
    for mod_name, syms in pack_specs:
        mod = importlib.import_module(mod_name)
        if mod_name.endswith("cad_native"):
            kernel_loader.kernels = lambda: full_core
            assert mod.bound() is full_core
            kernel_loader.kernels = lambda: empty_core
            try:
                mod.bound()
                raise AssertionError("expected KernelMissing")
            except mod.KernelMissing as e:
                assert "bw_cad_pairs" in str(e)
        elif mod_name.endswith(("measure_native", "segment_native")):
            kernel_loader.require = lambda: full_core
            assert mod.core() is full_core
            kernel_loader.require = lambda: empty_core
            try:
                mod.core()
                raise AssertionError("expected KernelsMissing")
            except kernel_loader.KernelsMissing:
                pass
        elif mod_name.endswith("organic_native"):
            kernel_loader.kernels = lambda: full_core
            assert mod.core() is full_core
            kernel_loader.kernels = lambda: empty_core
            assert mod.core() is None
        else:
            assert mod.bound(full_core) is full_core
            try:
                mod.bound(empty_core)
                raise AssertionError(f"expected AttributeError for {mod_name}")
            except AttributeError:
                pass
        for sym in syms:
            assert sym in full_core.functions and full_core.functions[sym].argtypes is not None and full_core.functions[sym].restype == ctypes.c_int32
            assert sym not in empty_core.functions
finally:
    kernel_loader.kernels, kernel_loader.require = orig_kernels, orig_require
print("ok")
`;
    expect(runPython(script)).toBe("ok");
  });
});
