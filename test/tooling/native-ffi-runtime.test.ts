import { spawnSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { repoRoot } from "../../scripts/lib/paths.js";
import { judgeKernel, type JudgeKernelOptions } from "../../src/judge/judge-kernels.js";

const FFI_DIR = join(repoRoot, "kernels", "src", "ffi");
const PYTHON = process.env["PYTHON"] ?? "python";

const BRIDGE_PREAMBLE = `
import ctypes, importlib, json, math, sys, types
sys.path.insert(0, "bridge")
bpy_stub, mathutils_stub, bvhtree_stub = types.ModuleType("bpy"), types.ModuleType("mathutils"), types.ModuleType("mathutils.bvhtree")
bvhtree_stub.BVHTree, mathutils_stub.Vector, mathutils_stub.Matrix, mathutils_stub.bvhtree = object, lambda *a: a, lambda *a: a, bvhtree_stub
sys.modules.update({"bpy": bpy_stub, "mathutils": mathutils_stub, "mathutils.bvhtree": bvhtree_stub})
for pkg, rel in (("blendworks_bridge", "bridge/blendworks_bridge"), ("blendworks_bridge.core", "bridge/blendworks_bridge/core"), ("blendworks_bridge.packs", "bridge/blendworks_bridge/packs")):
    mod = types.ModuleType(pkg)
    mod.__path__ = [rel]
    sys.modules[pkg] = mod
import numpy
kernel_loader = importlib.import_module("blendworks_bridge.core.kernel_loader")
`;

function rustExportSymbols(): string[] {
  const symbols = new Set<string>();
  for (const file of readdirSync(FFI_DIR).filter((name) => name.endsWith(".rs")).sort()) {
    const text = readFileSync(join(FFI_DIR, file), "utf8");
    for (const match of text.matchAll(/pub\s+(?:unsafe\s+)?extern\s+"C"\s+fn\s+(bw_[a-zA-Z0-9_]+)\s*\(/g)) {
      symbols.add(match[1]!);
    }
  }
  return [...symbols].sort();
}

function resolveKernelLibrary(env: NodeJS.ProcessEnv = process.env, options?: JudgeKernelOptions): string | null {
  const libraryPath = judgeKernel(env, options);
  if (libraryPath !== null) return libraryPath;
  if (env["BLENDWORKS_KERNELS"]?.trim().toLowerCase() === "require") {
    throw new Error("Native kernel library is required (BLENDWORKS_KERNELS=require) but judgeKernel() returned null");
  }
  return null;
}

function runPythonJson<T>(code: string, dllPath: string): T {
  const result = spawnSync(PYTHON, ["-c", code], {
    cwd: repoRoot,
    encoding: "utf8",
    maxBuffer: 8 * 1024 * 1024,
    env: {
      ...process.env,
      BLENDWORKS_KERNELS: "require",
      BLENDWORKS_KERNELS_LIB: dllPath,
    },
  });
  if (result.status !== 0) {
    throw new Error(`python exited with ${result.status}:\n${result.stdout}\n${result.stderr}`);
  }
  return JSON.parse(result.stdout.trim()) as T;
}

describe("live native Rust DLL to Python FFI runtime", () => {
  it("throws when BLENDWORKS_KERNELS=require and returns null when unset on a missing library path", () => {
    const missing = join(repoRoot, "kernels", "target", "release", "missing-native-kernel.dll");
    expect(() => resolveKernelLibrary({ BLENDWORKS_KERNELS: "require", BLENDWORKS_KERNELS_LIB: missing })).toThrow(/BLENDWORKS_KERNELS=require/);
    expect(resolveKernelLibrary({ BLENDWORKS_KERNELS_LIB: missing })).toBeNull();
    expect(resolveKernelLibrary({}, { releasePath: missing, distRoot: missing })).toBeNull();
  });

  it("resolves all 46 Rust extern C symbols and ABI_VERSION 5 on the real ctypes.CDLL", () => {
    const dllPath = resolveKernelLibrary();
    if (dllPath === null) return;
    const symbols = rustExportSymbols();
    expect(symbols).toHaveLength(46);
    const script = `${BRIDGE_PREAMBLE}
dll_path = ${JSON.stringify(dllPath)}
symbols = ${JSON.stringify(symbols)}
core, reason = kernel_loader.load(dll_path)
assert core is not None and reason is None, f"load failed: {reason}"
abi = int(core.handle.bw_abi_version())
missing = [name for name in symbols if not callable(getattr(core.handle, name, None))]
print(json.dumps({"abi": abi, "expectedAbi": kernel_loader.ABI_VERSION, "missing": missing, "resolved": len(symbols) - len(missing)}))
`;
    const result = runPythonJson<{ abi: number; expectedAbi: number; missing: string[]; resolved: number }>(script, dllPath);
    expect(result.abi).toBe(5);
    expect(result.expectedAbi).toBe(5);
    expect(result.missing).toEqual([]);
    expect(result.resolved).toBe(46);
  });

  it("binds all 9 pack native wrappers against the real loaded Core", () => {
    const dllPath = resolveKernelLibrary();
    if (dllPath === null) return;
    const script = `${BRIDGE_PREAMBLE}
core = kernel_loader.require()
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
bound_syms = set()
for mod_name, syms in pack_specs:
    mod = importlib.import_module(mod_name)
    if mod_name.endswith("cad_native"):
        assert mod.bound() is core
    elif mod_name.endswith(("measure_native", "segment_native", "organic_native")):
        assert mod.core() is core
    else:
        assert mod.bound(core) is core
    for sym in syms:
        fn = core.functions[sym]
        assert fn.argtypes is not None and fn.restype == ctypes.c_int32
        bound_syms.add(sym)
print(json.dumps({"packCount": len(pack_specs), "boundCount": len(bound_syms), "coreFunctionCount": len(core.functions)}))
`;
    const result = runPythonJson<{ packCount: number; boundCount: number; coreFunctionCount: number }>(script, dllPath);
    expect(result.packCount).toBe(9);
    expect(result.boundCount).toBe(20);
    expect(result.coreFunctionCount).toBe(43);
  });

  it("executes live bw_d8 and bw_dinf numerical kernels and marshals NativeError via bw_last_error", () => {
    const dllPath = resolveKernelLibrary();
    if (dllPath === null) return;
    const script = `${BRIDGE_PREAMBLE}
core, reason = kernel_loader.load(${JSON.stringify(dllPath)})
assert core is not None and reason is None, f"load failed: {reason}"
grid = kernel_loader.GridSpec(3, 3, 1.0, 1.0, 31)
heights = numpy.array([[10.0, 8.0, 6.0], [9.0, 7.0, 5.0], [8.0, 6.0, 4.0]], dtype=numpy.float64)
receivers = numpy.full(9, -1, dtype=numpy.int32)
resolved = ctypes.c_int64(0)
core.call("bw_d8", grid, 1, kernel_loader.describe(heights), kernel_loader.describe(receivers), resolved)
table = numpy.full(72, -1, dtype=numpy.int32)
shares = numpy.zeros(72, dtype=numpy.float64)
core.call("bw_dinf", grid, 1, kernel_loader.describe(heights), kernel_loader.describe(table), kernel_loader.describe(shares))
non_contig = numpy.asfortranarray(heights)
assert not non_contig.flags.c_contiguous
err_code, err_detail = None, None
try:
    core.call("bw_d8", grid, 1, kernel_loader.describe(non_contig), kernel_loader.describe(receivers), resolved)
    raise AssertionError("expected NativeError for non-contiguous buffer")
except kernel_loader.NativeError as err:
    err_code, err_detail = err.code, err.detail
centre = 4 * 8
print(json.dumps({
    "d8Center": int(receivers[4]),
    "d8Resolved": int(resolved.value),
    "dinfTargets": [int(table[centre]), int(table[centre + 1])],
    "dinfShares": [float(shares[centre]), float(shares[centre + 1])],
    "expectedDiagShare": math.atan(0.5) / (math.pi / 4.0),
    "errCode": err_code,
    "errDetail": err_detail,
}))
`;
    const result = runPythonJson<{
      d8Center: number;
      d8Resolved: number;
      dinfTargets: [number, number];
      dinfShares: [number, number];
      expectedDiagShare: number;
      errCode: number;
      errDetail: string;
    }>(script, dllPath);
    expect(result.d8Center).toBe(8);
    expect(result.d8Resolved).toBe(0);
    expect(result.dinfTargets).toEqual([5, 8]);
    expect(result.dinfShares[0] + result.dinfShares[1]).toBeCloseTo(1, 10);
    expect(result.dinfShares[1]).toBeCloseTo(result.expectedDiagShare, 10);
    expect(result.errCode).toBe(1);
    expect(result.errDetail).toContain("C-contiguous");
  });

  it("computes exact analytical gap with live cad_native.pair_table on two separated tetrahedra", () => {
    const dllPath = resolveKernelLibrary();
    if (dllPath === null) return;
    const script = `${BRIDGE_PREAMBLE}
cad_native = importlib.import_module("blendworks_bridge.packs.cad.cad_native")
verts_a = numpy.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]], dtype=numpy.float64)
faces = numpy.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]], dtype=numpy.int32)
verts_b = verts_a + numpy.array([2.5, 0.0, 0.0], dtype=numpy.float64)
table = cad_native.pair_table([(verts_a, faces), (verts_b, faces)], reach=10.0, finest=0.1, rows=8, threads=2)
print(json.dumps({"shape": list(table.shape), "gap": float(table[0, 0]), "overlap": float(table[0, 1]), "evaluated": float(table[0, 2])}))
`;
    const result = runPythonJson<{ shape: number[]; gap: number; overlap: number; evaluated: number }>(script, dllPath);
    expect(result.shape).toEqual([1, 3]);
    expect(Math.abs(result.gap - 1.5)).toBeLessThan(1e-5);
    expect(result.overlap).toBe(0);
    expect(result.evaluated).toBe(1);
  });

  it("loads judge_native.use and evaluates visible_flags on a 3-triangle lid-over-base scene", () => {
    const dllPath = resolveKernelLibrary();
    if (dllPath === null) return;
    const script = `
import json, sys
sys.path.insert(0, "bridge/judge")
import judge_native
judge_native.use(${JSON.stringify(dllPath)})
vertices = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (-5.0, -5.0, 0.5), (5.0, -5.0, 0.5), (0.0, 5.0, 0.5), (-5.0, -5.0, -0.5), (0.0, 5.0, -0.5), (5.0, -5.0, -0.5)]
triangles = [(0, 1, 2), (3, 4, 5), (6, 7, 8)]
faces = [0, 1, 2]
directions = [(0.0, 0.0, 1.0), (0.0, 0.0, -1.0), (0.6, 0.0, 0.8), (0.0, 0.6, -0.8)]
flags = judge_native.visible_flags(vertices, triangles, faces, directions, 1e-6, 1e-5, [0, 1])
print(json.dumps({"available": judge_native.available(), "engine": judge_native.engine(), "flags": flags}))
`;
    const result = runPythonJson<{ available: boolean; engine: string; flags: boolean[] }>(script, dllPath);
    expect(result.available).toBe(true);
    expect(result.engine).toBe("native");
    expect(result.flags).toEqual([false, true]);
  });
});
