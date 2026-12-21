import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { repoRoot } from "../../scripts/lib/paths.js";

function runPython(script: string): string {
  const prelude = `import sys, types
from types import SimpleNamespace
bpy = types.ModuleType("bpy")
bpy.context = SimpleNamespace(scene=SimpleNamespace(objects=[]), view_layer=SimpleNamespace(objects=SimpleNamespace(active=None), update=lambda: None))
sys.modules["bpy"] = bpy
class Stub:
    def __init__(self, *args, **kwargs):
        pass
mathutils = types.ModuleType("mathutils")
mathutils.Euler = Stub
mathutils.Matrix = Stub
mathutils.Quaternion = Stub
mathutils.Vector = Stub
bvhtree = types.ModuleType("mathutils.bvhtree")
bvhtree.BVHTree = Stub
geometry = types.ModuleType("mathutils.geometry")
geometry.tessellate_polygon = lambda *args: []
mathutils.bvhtree = bvhtree
mathutils.geometry = geometry
sys.modules["mathutils"] = mathutils
sys.modules["mathutils.bvhtree"] = bvhtree
sys.modules["mathutils.geometry"] = geometry
sys.modules["bmesh"] = types.ModuleType("bmesh")
`;
  return execFileSync("python", ["-c", `${prelude}${script}`], { cwd: repoRoot, env: { ...process.env, PYTHONPATH: join(repoRoot, "bridge") }, encoding: "utf8" });
}

describe("python bugbear fixes", () => {
  it("caches phenology.Field per instance and allows garbage collection", () => {
    const out = runPython(`
import gc, weakref
from blendworks_bridge.packs.materials import phenology

f1 = phenology.Field(None)
f2 = phenology.Field(None)
group = next(iter(phenology.GRASS_GROUPS))
species = next(iter(phenology.TREE_SPECIES))
g1 = f1.grass_year(group)
assert f1.grass_year(group) is g1
assert f2.grass_year(group) is not g1
t1 = f1.tree_year(species)
assert f1.tree_year(species) is t1
assert f2.tree_year(species) is not t1
assert isinstance(f2.grass(group), dict)
assert isinstance(f2.tree(species), dict)

ref = weakref.ref(f1)
del g1, t1, f1
gc.collect()
assert ref() is None
print("ok")
`);
    expect(out.trim()).toBe("ok");
  });

  it("builds handler.error_reply cleanly for zero and multiple ERROR_DETAIL contributors", () => {
    const out = runPython(`
from blendworks_bridge.core import handler, hooks
from blendworks_bridge.core.errors import BridgeError

err = BridgeError("bad_args", "invalid")
saved = list(hooks.ERROR_DETAIL.entries)
try:
    hooks.ERROR_DETAIL.entries.clear()
    empty = handler.error_reply(42, err, where="test")
    assert empty == {"id": 42, "ok": False, "error": {"code": "bad_args", "message": "invalid"}}
    assert "detail" not in empty["error"]

    calls = []
    hooks.ERROR_DETAIL.add(1, lambda e, w: (calls.append(("first", e.code, w)), {"step": 1})[1])
    hooks.ERROR_DETAIL.add(2, lambda e, w: (calls.append(("second", e.code, w)), {"step": 2})[1])
    multi = handler.error_reply("req-1", err, where="ctx")
    assert calls == [("first", "bad_args", "ctx"), ("second", "bad_args", "ctx")]
    assert multi == {"id": "req-1", "ok": False, "error": {"code": "bad_args", "message": "invalid", "detail": {"step": 2}}}
finally:
    hooks.ERROR_DETAIL.entries[:] = saved
print("ok")
`);
    expect(out.trim()).toBe("ok");
  });

  it("uses module-level ARC_STEP default in prop_tools_more.arc", () => {
    const out = runPython(`
import math
from blendworks_bridge.packs.products import prop_tools_more

assert prop_tools_more.ARC_STEP == math.radians(7.5)
pts = prop_tools_more.arc((0.0, 0.0), 1.0, 0.0, math.pi / 2.0)
assert len(pts) == 13
assert math.isclose(pts[0][0], 1.0, abs_tol=1e-9) and math.isclose(pts[0][1], 0.0, abs_tol=1e-9)
assert math.isclose(pts[-1][0], 0.0, abs_tol=1e-9) and math.isclose(pts[-1][1], 1.0, abs_tol=1e-9)
coarse = prop_tools_more.arc((0.0, 0.0), 2.0, 0.0, math.pi / 2.0, step=math.pi)
assert len(coarse) == 3
print("ok")
`);
    expect(out.trim()).toBe("ok");
  });

  it("chains exceptions explicitly in glass_native and cloth_native", () => {
    const out = runPython(`
import ctypes, numpy
from types import SimpleNamespace
from blendworks_bridge.core import kernel_loader
from blendworks_bridge.packs.glass import glass_native
from blendworks_bridge.packs.textiles import cloth_native

orig_glass = AttributeError("missing bw_glass_blow")
orig_cloth = AttributeError("missing bw_cloth_step")
saved_require = kernel_loader.require
try:
    kernel_loader.require = lambda: SimpleNamespace(bind=lambda *_: (_ for _ in ()).throw(orig_glass))
    try:
        glass_native.chosen_kernels("kernels")
        raise AssertionError("expected KernelsMissing")
    except kernel_loader.KernelsMissing as err:
        assert err.__cause__ is orig_glass

    kernel_loader.require = lambda: SimpleNamespace(bind=lambda *_: (_ for _ in ()).throw(orig_cloth))
    try:
        cloth_native.chosen_kernels("kernels")
        raise AssertionError("expected KernelsMissing")
    except kernel_loader.KernelsMissing as err:
        assert err.__cause__ is orig_cloth
finally:
    kernel_loader.require = saved_require

step = object.__new__(cloth_native.NativeStep)
step.law = cloth_native.ClothLaw()
step.described = []
step.out = numpy.zeros(2, dtype=numpy.float64)
step.query = lambda *_: 0
saved_err = RuntimeError("callback boom")
step.error = saved_err
step.core = SimpleNamespace(call=lambda *_: (_ for _ in ()).throw(kernel_loader.NativeError(1, "native fail")))
run = SimpleNamespace(points=numpy.zeros((1, 3), dtype=numpy.float64), velocity=numpy.zeros((1, 3), dtype=numpy.float64))
try:
    step.advance(run, 0.0)
    raise AssertionError("expected RuntimeError")
except RuntimeError as err:
    assert err is saved_err
    assert err.__cause__ is None
    assert err.__suppress_context__ is True
print("ok")
`);
    expect(out.trim()).toBe("ok");
  });

  it("binds loop variables cleanly in floor_patterns.clip and organic_refine", () => {
    const out = runPython(`
import numpy
from blendworks_bridge.packs.interiors import floor_patterns
from blendworks_bridge.packs.organic import organic_refine

clipped = floor_patterns.clip([(-1.0, -1.0), (2.0, -1.0), (2.0, 2.0), (-1.0, 2.0)], [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
assert len(clipped) == 4
assert set((round(x, 6), round(y, 6)) for x, y in clipped) == {(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)}

verts = numpy.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
tris = numpy.array([[0, 1, 2]], dtype=numpy.int64)
saved_split, saved_edges, saved_off, saved_str = organic_refine.split_round, organic_refine.edges_to_split, organic_refine.offsets_of, organic_refine.stretched
seen = []
try:
    organic_refine.edges_to_split = lambda v, e, g, c, b: (seen.append(("edges", v.shape[0])), numpy.zeros(len(e), dtype=bool))[1]
    organic_refine.split_round = lambda v, n, t, fn: (fn(numpy.array([[0, 1]])), None)[1]
    organic_refine.refined(verts, tris, None, None, [])
    organic_refine.offsets_of = lambda v, n, g, c, b, first=0: numpy.zeros(len(v) - first)
    organic_refine.stretched = lambda b, n, o, e, bl: (seen.append(("stretched", b.shape[0], n.shape[0], o.shape[0])), numpy.zeros(len(e), dtype=bool))[1]
    organic_refine.detailed(verts, tris, None, None, [object()])
finally:
    organic_refine.split_round, organic_refine.edges_to_split, organic_refine.offsets_of, organic_refine.stretched = saved_split, saved_edges, saved_off, saved_str
assert seen == [("edges", 3), ("edges", 3), ("stretched", 3, 3, 3)]
print("ok")
`);
    expect(out.trim()).toBe("ok");
  });
});
