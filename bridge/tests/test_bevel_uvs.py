import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run
from blendworks_bridge.packs.modelling import bevel_uvs


def merged_vertices(obj):
    uv = obj.data.uv_layers[0].data
    loops = {}
    for loop in obj.data.loops:
        loops.setdefault(loop.vertex_index, []).append(tuple(uv[loop.index].uv))
    return {vert: values[0] for vert, values in loops.items() if len(values) > 1 and len(set(values)) == 1}


def bevelled_box(bridge, name, location):
    bridge.ok("add_primitive", type="cube", name=name, size=0.5, location=location)
    bridge.ok("transform", name=name, scale=[1.6, 1.0, 0.8])
    bridge.ok("apply_transform", name=name)
    result = bridge.ok("bevel", name=name, width=0.015, segments=2)
    assert result["settled_uvs"] > 0, result
    return bpy.data.objects[name]


def test_the_uvs_a_bevel_merges_stay_inside_the_texture_square(bridge):
    obj = bevelled_box(bridge, "Box", [0.0, 0.0, 0.0])
    merged = merged_vertices(obj)
    assert len(merged) >= 8, len(merged)
    for vert, uv in merged.items():
        assert 0.0 <= uv[0] <= 1.0 and 0.0 <= uv[1] <= 1.0, (vert, uv)


def test_a_bevel_gives_the_same_uv_bits_whatever_else_the_scene_holds(bridge):
    alone = bevelled_box(bridge, "Alone", [0.0, 0.0, 0.0])
    alone_uvs = [tuple(loop.uv) for loop in alone.data.uv_layers[0].data]
    for index in range(40):
        bridge.ok("add_primitive", type="ico_sphere", name=f"Filler{index}", radius=0.1, subdivisions=3, location=[index, 3.0, 0.0])
    crowded = bevelled_box(bridge, "Crowded", [0.0, 0.0, 0.0])
    crowded_uvs = [tuple(loop.uv) for loop in crowded.data.uv_layers[0].data]
    diff = [(loop.index, loop.vertex_index, alone_uvs[loop.index], crowded_uvs[loop.index]) for loop in crowded.data.loops if alone_uvs[loop.index] != crowded_uvs[loop.index]]
    assert not diff, (len(diff), diff[:3], sorted(merged_vertices(crowded))[:20])


def test_a_face_uv_is_the_affine_map_of_the_face_corners_in_a_fixed_order(bridge):
    corners = [((0.0, 0.0, 0.0), [(0.0, 0.0)]), ((2.0, 0.0, 0.0), [(1.0, 0.0)]), ((2.0, 1.0, 0.0), [(1.0, 0.5)]), ((0.0, 1.0, 0.0), [(0.0, 0.5)])]
    assert bevel_uvs.face_uv(corners, (0.5, 0.25, 0.0), 0) == (0.25, 0.125)
    assert bevel_uvs.face_uv([corners[0], corners[1], ((4.0, 0.0, 0.0), [(2.0, 0.0)])], (1.0, 0.0, 0.0), 0) is None



run(globals())
