import { execFileSync } from "node:child_process";
import { delimiter, join } from "node:path";
import { describe, expect, it } from "vitest";
import { repoRoot } from "../../scripts/lib/paths.js";

const PYTHON = process.env["PYTHON"] ?? (process.platform === "win32" ? "python" : "python3");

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
try:
    import numpy
    HAS_NUMPY = True
except ModuleNotFoundError:
    HAS_NUMPY = False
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
    numpy.bool_ = bool
    numpy.dtype = lambda value: value if isinstance(value, _DType) else _DType(str(value))
    class _FakeArray:
        def __init__(self, shape, dtype):
            self.shape, self.dtype = shape, dtype
            self.size = 1
            for dim in shape:
                self.size *= dim
            self.flags = SimpleNamespace(c_contiguous=True, writeable=True)
            self.ctypes = SimpleNamespace(data=0)
        def __len__(self):
            return self.shape[0]
        def __getitem__(self, item):
            return self
        def __add__(self, other):
            return self
        def __mul__(self, other):
            return self
        def astype(self, dtype):
            return _FakeArray(self.shape, numpy.dtype(dtype))
    def _shape(value):
        if isinstance(value, _FakeArray):
            return value.shape
        if isinstance(value, (list, tuple)):
            return (len(value), *_shape(value[0])) if value and isinstance(value[0], (list, tuple)) else (len(value),)
        return (1,)
    numpy.ndarray = _FakeArray
    numpy.array = lambda value, dtype=None: _FakeArray(_shape(value), numpy.dtype(dtype or numpy.float64))
    numpy.asarray = lambda value, dtype=None: value if isinstance(value, _FakeArray) else numpy.array(value, dtype)
    numpy.ascontiguousarray = numpy.asarray
    numpy.zeros = lambda shape, dtype=None: _FakeArray((shape,) if isinstance(shape, int) else tuple(shape), numpy.dtype(dtype or numpy.float64))
    sys.modules["numpy"] = numpy
`;
  const pythonPath = process.env["PYTHONPATH"]
    ? `${process.env["PYTHONPATH"]}${delimiter}${join(repoRoot, "bridge")}`
    : join(repoRoot, "bridge");
  return execFileSync(PYTHON, ["-c", `${prelude}${script}`], { cwd: repoRoot, env: { ...process.env, PYTHONPATH: pythonPath }, encoding: "utf8" });
}

describe("python bugbear fixes", () => {
  it("caches phenology.Field per instance and allows garbage collection", () => {
    const out = runPython(`
import gc, weakref
from blendworks_bridge.packs.materials import phenology
if not HAS_NUMPY:
    class _StubYear:
        def __init__(self, climate, key):
            self.climate, self.key = climate, key
        def state(self, day):
            return {"day": day}
    phenology.GrassYear = phenology.TreeYear = _StubYear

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
saved_split, saved_edges, saved_off, saved_str, saved_norm = organic_refine.split_round, organic_refine.edges_to_split, organic_refine.offsets_of, organic_refine.stretched, organic_refine.vertex_normals
seen = []
try:
    if not HAS_NUMPY:
        organic_refine.vertex_normals = lambda v, t: v
    organic_refine.edges_to_split = lambda v, e, g, c, b: (seen.append(("edges", v.shape[0])), numpy.zeros(len(e), dtype=bool))[1]
    organic_refine.split_round = lambda v, n, t, fn: (fn(numpy.array([[0, 1]])), None)[1]
    organic_refine.refined(verts, tris, None, None, [])
    organic_refine.offsets_of = lambda v, n, g, c, b, first=0: numpy.zeros(len(v) - first)
    organic_refine.stretched = lambda b, n, o, e, bl: (seen.append(("stretched", b.shape[0], n.shape[0], o.shape[0])), numpy.zeros(len(e), dtype=bool))[1]
    organic_refine.detailed(verts, tris, None, None, [object()])
finally:
    organic_refine.split_round, organic_refine.edges_to_split, organic_refine.offsets_of, organic_refine.stretched, organic_refine.vertex_normals = saved_split, saved_edges, saved_off, saved_str, saved_norm
assert seen == [("edges", 3), ("edges", 3), ("stretched", 3, 3, 3)]
print("ok")
`);
    expect(out.trim()).toBe("ok");
  });
});
