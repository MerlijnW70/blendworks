import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import close, run
from blendworks_bridge.core.mesh_attributes import write_attributes, write_float_attribute
from blendworks_bridge.packs.terrain.grading import (
    grade_heights,
    point_to_polygon_distance,
    point_to_polyline_distance,
    smoothstep,
)


def _attr(mesh, name):
    attr = mesh.attributes[name]
    out = numpy.empty(len(attr.data))
    attr.data.foreach_get("value", out)
    return out


def _world_verts(obj):
    mesh = obj.data
    local = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", local)
    m = numpy.array(obj.matrix_world)
    return local.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def test_pure_numpy_grading_math(bridge):
    s = smoothstep(2.0, 6.0, numpy.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0]))
    assert numpy.allclose(s, [0.0, 0.0, 0.15625, 0.5, 0.84375, 1.0, 1.0], atol=1e-12)
    square = [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0]]
    xs = numpy.array([2.0, 0.0, 5.0, 7.0, -3.0])
    ys = numpy.array([2.0, 2.0, 2.0, 8.0, 0.0])
    d_poly = point_to_polygon_distance(xs, ys, square)
    assert numpy.allclose(d_poly, [0.0, 0.0, 1.0, 5.0, 3.0], atol=1e-12)
    poly_deg = [[0.0, 0.0], [0.0, 0.0], [4.0, 0.0], [4.0, 4.0]]
    d_line = point_to_polyline_distance(numpy.array([0.0, 2.0, 4.0, 7.0]), numpy.array([0.0, 3.0, 2.0, 4.0]), poly_deg)
    assert numpy.all(numpy.isfinite(d_line))
    assert numpy.allclose(d_line, [0.0, 2.0, 0.0, 3.0], atol=1e-12)
    close(float(point_to_polyline_distance(numpy.array([3.0]), numpy.array([4.0]), [[0.0, 0.0], [0.0, 0.0]])[0]), 5.0, 1e-12)
    gx = numpy.array([2.0, 5.0, 10.0, 10.0, 11.0, 12.0, 20.0])
    gy = numpy.array([2.0, 2.0, 0.0, 0.5, 1.0, 2.0, 20.0])
    gz = numpy.array([1.0, 2.0, 3.0, 3.0, 3.0, 3.0, 5.0])
    pads = [{"polygon": square, "height": 10.0, "blend": 2.0}]
    paths = [{"points": [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]], "width": 2.0, "blend": 2.0, "depth": -0.5, "crown": 0.2}]
    nz, pw, rw = grade_heights(gx, gy, gz, pads, paths)
    close(nz[0], 10.0, 1e-9)
    close(pw[0], 1.0, 1e-9)
    close(rw[0], 0.0, 1e-9)
    close(pw[1], 0.5, 1e-9)
    close(rw[1], 0.25, 1e-9)
    close(nz[1], 5.875, 1e-9)
    close(nz[2], 2.7, 1e-9)
    close(nz[3], 2.7, 1e-9)
    close(nz[4], 2.5, 1e-9)
    close(nz[5], 2.75, 1e-9)
    close(nz[6], 5.0, 1e-9)
    close(rw[6], 0.0, 1e-9)
    masked, _, _ = grade_heights(gx, gy, gz, pads, paths, mask=numpy.array([0.0, 0.5, 1.0, 1.0, 1.0, 1.0, 1.0]))
    close(masked[0], 1.0, 1e-9)
    close(masked[1], 3.9375, 1e-9)
    auto_in, _, _ = grade_heights(numpy.array([1.0, 3.0, 9.0]), numpy.array([1.0, 3.0, 9.0]), numpy.array([2.0, 6.0, 20.0]), [{"polygon": square, "blend": 1.0}], [])
    close(auto_in[0], 4.0, 1e-9)
    close(auto_in[1], 4.0, 1e-9)
    auto_near, _, _ = grade_heights(numpy.array([4.5, 9.0]), numpy.array([2.0, 9.0]), numpy.array([7.0, 20.0]), [{"polygon": square, "blend": 2.0}], [])
    close(auto_near[0], 7.0, 1e-9)


def test_single_heightfield_pad_path_attributes_and_materials(bridge):
    bridge.ok("heightfield", name="Hill", size=[20.0, 20.0], resolution=21, height=4.0, seed=3, attributes=["slope", "height", "curvature"])
    bridge.ok("add_material", name="Concrete", base_color=[0.6, 0.6, 0.6, 1.0])
    bridge.ok("add_material", name="Gravel", base_color=[0.4, 0.35, 0.3, 1.0])
    pad = {"polygon": [[-3.0, -3.0], [3.0, -3.0], [3.0, 3.0], [-3.0, 3.0]], "height": 5.0, "blend": 2.0, "material": "Concrete"}
    path = {"points": [[-9.0, 6.0], [0.0, 6.0], [0.0, 6.0], [9.0, 6.0]], "width": 2.0, "blend": 1.5, "depth": -0.4, "crown": 0.1, "material": "Gravel"}
    res = bridge.ok("terrain_grade", name="Hill", pads=[pad], paths=[path])
    assert set(res) >= {"name", "tiles", "pads_applied", "paths_applied", "cut_volume", "fill_volume", "height_range", "attributes", "seconds"}
    assert res["name"] == "Hill" and res["tiles"] == ["Hill"]
    assert res["pads_applied"] == 1 and res["paths_applied"] == 1
    assert res["fill_volume"] > 0.0 and res["cut_volume"] > 0.0
    assert res["seconds"] >= 0.0 and res["height_range"][0] <= res["height_range"][1]
    assert set(res["attributes"]["Hill"]) == {"slope", "height", "curvature"}
    obj = bpy.data.objects["Hill"]
    verts = _world_verts(obj)
    inside = (numpy.abs(verts[:, 0]) <= 3.0 + 1e-6) & (numpy.abs(verts[:, 1]) <= 3.0 + 1e-6)
    assert numpy.allclose(verts[inside, 2], 5.0, atol=1e-4)
    g_pad = _attr(obj.data, "graded_pad")
    g_path = _attr(obj.data, "graded_path")
    assert g_pad[inside].min() > 0.99 and g_pad.min() == 0.0
    assert g_path.max() > 0.99 and g_path[inside].max() < 1e-6
    mat_names = [m.name for m in obj.data.materials]
    assert "Concrete" in mat_names and "Gravel" in mat_names
    c_idx = mat_names.index("Concrete")
    g_idx = mat_names.index("Gravel")
    poly_mats = [p.material_index for p in obj.data.polygons]
    assert c_idx in poly_mats and g_idx in poly_mats
    bridge.ok("terrain_grade", name="Hill", pads=[pad])
    assert len(obj.data.materials) == len(mat_names)


def test_multitile_grading_preserves_shared_edge_and_mask(bridge):
    bridge.ok("heightfield", name="T0", size=[10.0, 10.0], resolution=11, height=2.0, seed=1, tile=[0, 0])
    bridge.ok("heightfield", name="T1", size=[10.0, 10.0], resolution=11, height=2.0, seed=1, tile=[1, 0])
    v0_init = _world_verts(bpy.data.objects["T0"])
    sx = float(v0_init[:, 0].max())
    cy = float(0.5 * (v0_init[:, 1].min() + v0_init[:, 1].max()))
    res = bridge.ok(
        "terrain_grade",
        name="T0",
        names=["T1"],
        pads=[{"polygon": [[sx - 2.0, cy - 2.0], [sx + 2.0, cy - 2.0], [sx + 2.0, cy + 2.0], [sx - 2.0, cy + 2.0]], "height": 4.0, "blend": 1.5}],
    )
    assert res["tiles"] == ["T0", "T1"] and res["pads_applied"] == 1
    v0 = _world_verts(bpy.data.objects["T0"])
    v1 = _world_verts(bpy.data.objects["T1"])
    edge0 = v0[numpy.abs(v0[:, 0] - sx) < 1e-4]
    edge1 = v1[numpy.abs(v1[:, 0] - sx) < 1e-4]
    order0 = numpy.argsort(edge0[:, 1])
    order1 = numpy.argsort(edge1[:, 1])
    assert numpy.allclose(edge0[order0, 2], edge1[order1, 2], atol=1e-5)
    assert numpy.any(numpy.abs(edge0[:, 2] - 4.0) < 1e-4)
    for name in ("T0", "T1"):
        mesh = bpy.data.objects[name].data
        write_float_attribute(mesh, "protect", numpy.zeros(len(mesh.vertices)))
    before = _world_verts(bpy.data.objects["T0"])[:, 2].copy()
    bridge.ok("terrain_grade", name="T0", names=["T1"], pads=[{"polygon": [[-2.0, -2.0], [2.0, -2.0], [2.0, 2.0], [-2.0, 2.0]], "height": 9.0, "blend": 1.0}], mask="protect")
    assert numpy.allclose(_world_verts(bpy.data.objects["T0"])[:, 2], before, atol=1e-6)


def test_general_non_grid_mesh_and_masks(bridge):
    bridge.ok("add_primitive", type="ico_sphere", name="Rock", radius=4.0, subdivisions=3, location=[2.0, -1.0, 1.0], rotation=[10.0, 0.0, 25.0])
    obj = bpy.data.objects["Rock"]
    write_attributes(obj, ["height"])
    res = bridge.ok(
        "terrain_grade",
        name="Rock",
        pads=[{"polygon": [[0.5, -2.5], [3.5, -2.5], [3.5, 0.5], [0.5, 0.5]], "height": 3.0, "blend": 1.0}],
    )
    assert res["tiles"] == ["Rock"] and "height" in res["attributes"]["Rock"] and (res["cut_volume"] > 0.0 or res["fill_volume"] > 0.0)
    after = _world_verts(obj)
    inside = (after[:, 0] >= 0.5) & (after[:, 0] <= 3.5) & (after[:, 1] >= -2.5) & (after[:, 1] <= 0.5)
    assert inside.any() and numpy.allclose(after[inside, 2], 3.0, atol=1e-4)
    assert _attr(obj.data, "graded_pad")[inside].min() > 0.99
    vg = obj.vertex_groups.new(name="vg_mask")
    vg.add([0], 0.0, "REPLACE")
    vg.add([1], 0.5, "REPLACE")
    z0, z1 = _world_verts(obj)[0, 2], _world_verts(obj)[1, 2]
    bridge.ok("terrain_grade", name="Rock", paths=[{"points": [[-5.0, -1.0], [8.0, -1.0]], "width": 8.0, "blend": 1.0, "depth": -1.0, "crown": 0.0}], mask="vg_mask")
    close(_world_verts(obj)[0, 2], z0, 1e-5)
    assert abs(_world_verts(obj)[1, 2] - z1) > 1e-3
    write_float_attribute(obj.data, "pt_mask", numpy.zeros(len(obj.data.vertices)))
    before = _world_verts(obj)[:, 2].copy()
    bridge.ok("terrain_grade", name="Rock", pads=[{"polygon": [[-5.0, -5.0], [9.0, -5.0], [9.0, 9.0], [-5.0, 9.0]], "height": 12.0, "blend": 1.0}], mask="pt_mask")
    assert numpy.allclose(_world_verts(obj)[:, 2], before, atol=1e-5)


def test_error_cases(bridge):
    bridge.ok("heightfield", name="Grid", size=[10.0, 10.0], resolution=9, height=1.0, seed=2)
    bridge.ok("add_primitive", type="ico_sphere", name="Sphere", radius=2.0, subdivisions=2)
    bridge.refuse("terrain_grade", "bad_args", name="Grid")
    bridge.refuse("terrain_grade", "bad_args", name="Grid", pads=[], paths=[])
    bridge.refuse("terrain_grade", "bad_args", name="Grid", pads=[{"polygon": [[0.0, 0.0], [1.0, 0.0]]}])
    bridge.refuse("terrain_grade", "bad_args", name="Grid", paths=[{"points": [[0.0, 0.0]]}])
    bridge.refuse("terrain_grade", "not_found", name="Grid", pads=[{"polygon": [[0.0, 0.0], [2.0, 0.0], [1.0, 2.0]], "material": "MissingMat"}])
    bridge.refuse("terrain_grade", "not_found", name="Grid", pads=[{"polygon": [[0.0, 0.0], [2.0, 0.0], [1.0, 2.0]]}], mask="NoSuchMask")
    bridge.refuse("terrain_grade", "not_found", name="Sphere", pads=[{"polygon": [[0.0, 0.0], [2.0, 0.0], [1.0, 2.0]]}], mask="NoSuchMask")


run(globals())
