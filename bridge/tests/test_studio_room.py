import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
from mathutils import Vector

from harness import run

from blendworks_bridge.packs.interiors.floor_build import CHAMFER
from blendworks_bridge.packs.interiors.floor_features import KNOT_R
from blendworks_bridge.packs.interiors.floor_materials import OLD_BOARDS, OLD_FEATURES
from blendworks_bridge.packs.interiors.interior_masks import layers_of
from blendworks_bridge.packs.interiors.studio_room import PARTS, PLASTER_WAVE, WALL_GAP

BOXES = {"vase": ([0.12, 0.12, 0.3], [0.4, -0.2, 0.0]), "sofa": ([2.1, 0.9, 0.85], [-1.0, 0.5, 0.0])}
VIEWS = ((35.0, 25.0, 70.0), (90.0, 25.0, 70.0), (145.0, 25.0, 70.0), (-20.0, 25.0, 70.0), (0.0, 0.0, 35.0))
FRAME_POINTS = [(u, v) for u in (0.02, 0.5, 0.98) for v in (0.02, 0.5, 0.98)]


def box(bridge, name, size, at):
    bridge.ok("add_primitive", type="cube", name=name, size=1.0, location=[at[0], at[1], at[2] + size[2] / 2.0])
    bridge.ok("transform", name=name, scale=size)
    bridge.ok("apply_transform", name=name)


def bounds(obj):
    points = np.array([tuple(obj.matrix_world @ Vector(corner)) for corner in obj.bound_box])
    return points.min(axis=0), points.max(axis=0)


def mesh_points(obj):
    return np.array([tuple(obj.matrix_world @ vert.co) for vert in obj.data.vertices])


def frame_ray(camera, u, v):
    scene = bpy.context.scene
    frame = camera.data.view_frame(scene=scene)
    top_left, bottom_left, top_right = frame[3], frame[2], frame[0]
    local = top_left + (top_right - top_left) * u + (bottom_left - top_left) * v
    origin = camera.matrix_world.translation
    return origin, (camera.matrix_world @ local - origin).normalized()


def hits_in_frame(camera):
    found = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for u, v in FRAME_POINTS:
        origin, direction = frame_ray(camera, u, v)
        hit, _, _, _, obj, _ = bpy.context.scene.ray_cast(depsgraph, origin, direction)
        found.append(obj.name if hit else None)
    return found


def test_a_room_stands_small_and_large_objects_on_its_floor_before_a_wall_they_do_not_touch(bridge):
    for name, (size, at) in BOXES.items():
        for azimuth, elevation, lens in VIEWS:
            bridge.ok("new_scene")
            box(bridge, name, size, at)
            shot = bridge.ok("photo_studio", names=[name], setting="room", azimuth=azimuth, elevation=elevation, lens=lens)
            assert sorted(shot["set"]["parts"]) == sorted(PARTS) and all(bpy.data.objects.get(part) for part in PARTS)
            low, high = bounds(bpy.data.objects[name])
            floor_top = mesh_points(bpy.data.objects["studio_floor"])[:, 2].max()
            assert abs(floor_top - low[2]) < 0.004, (name, azimuth, floor_top)
            wall_low, wall_high = bounds(bpy.data.objects["studio_wall"])
            apart = np.maximum(wall_low[:2] - high[:2], low[:2] - wall_high[:2])
            assert apart.max() >= WALL_GAP[0] - 1e-6, (name, azimuth, apart.tolist())
            camera = bpy.data.objects[shot["camera"]]
            centre = (low + high) / 2.0
            wall_side = (wall_low + wall_high) / 2.0 - centre
            assert float(np.dot(wall_side[:2], (np.array(camera.location) - centre)[:2])) < 0.0, (name, azimuth)
            seen = hits_in_frame(camera)
            assert None not in seen and set(seen) <= set(PARTS) | {name}, (name, azimuth, seen)


def long_axis(points):
    centred = points[:, :2] - points[:, :2].mean(axis=0)
    _, _, axes = np.linalg.svd(centred, full_matrices=False)
    return axes[0]


def test_floorboards_run_along_the_wall_and_the_floor_stands_apart_from_the_object(bridge):
    for azimuth in (35.0, 70.0, -120.0):
        bridge.ok("new_scene")
        box(bridge, "crate", [0.5, 0.4, 0.45], [0.0, 0.0, 0.0])
        shot = bridge.ok("photo_studio", names=["crate"], setting="room", azimuth=azimuth)
        normal = np.array(shot["set"]["report"]["wall_normal"])
        floor = bpy.data.objects["studio_floor"]
        tops = [polygon for polygon in floor.data.polygons if polygon.normal.z > 0.99 and polygon.area > 0.05]
        across = [abs(float(np.dot(long_axis(np.array([tuple(floor.data.vertices[index].co) for index in polygon.vertices])), normal))) for polygon in tops]
        assert len(tops) > 50 and max(across) < 0.02, (azimuth, max(across))
    chosen = {}
    for tone in (0.8, 0.02):
        bridge.ok("new_scene")
        box(bridge, "crate", [0.5, 0.4, 0.45], [0.0, 0.0, 0.0])
        bridge.ok("add_material", name=f"paint_{tone}", base_color=[tone, tone, tone, 1.0])
        bridge.ok("assign_material", name="crate", material=f"paint_{tone}")
        chosen[tone] = bridge.ok("photo_studio", names=["crate"], setting="room")["set"]["report"]["floor"]
    assert chosen == {0.8: "old_oak", 0.02: "old_pine"}, chosen


def board_sizes(floor, normal):
    along = np.array([normal[1], -normal[0]])
    sizes, scales = [], []
    uv = floor.data.uv_layers["UVMap"].data
    for polygon in floor.data.polygons:
        if polygon.normal.z < 0.99 or polygon.area > 1.0:
            continue
        points = np.array([tuple(floor.data.vertices[index].co)[:2] for index in polygon.vertices])
        length = np.ptp(points @ along)
        uvs = np.array([tuple(uv[index].uv) for index in polygon.loop_indices])
        sizes.append((np.ptp(points @ normal), length))
        scales.append(np.ptp(uvs[:, 0]) / max(length, 1e-9))
    return np.array(sizes), np.array(scales)


def test_an_old_floor_has_its_cited_boards_in_random_lengths_many_figures_and_filled_joints(bridge):
    bridge.ok("new_scene")
    box(bridge, "crate", [0.5, 0.4, 0.45], [0.0, 0.0, 0.0])
    shot = bridge.ok("photo_studio", names=["crate"], setting="room", floor="old_oak")
    floor = bpy.data.objects["studio_floor"]
    sizes, scales = board_sizes(floor, np.array(shot["set"]["report"]["wall_normal"]))
    whole = sizes[sizes[:, 1] < 2.2]
    face_width = OLD_BOARDS["old_oak"]["width"] - 2.0 * CHAMFER
    assert abs(np.median(whole[:, 0]) - face_width) < 0.003, np.median(whole[:, 0])
    assert whole[:, 1].std() / whole[:, 1].mean() > 0.3 and whole[:, 1].max() <= OLD_BOARDS["old_oak"]["length_max"] + 1e-3
    assert scales.std() / scales.mean() > 0.1
    fill = [polygon for polygon in floor.data.polygons if polygon.area > 1.0]
    top = max(vertex.co.z for vertex in floor.data.vertices)
    assert len(fill) == 1 and abs(fill[0].center.z - (top - 0.002)) < 0.0012
    assert floor.material_slots[fill[0].material_index].material.name == "studio_floor_joint"


def test_an_old_deal_floor_has_knots_nail_heads_at_the_joists_and_a_plaster_wall(bridge):
    bridge.ok("new_scene")
    box(bridge, "crate", [0.5, 0.4, 0.45], [0.0, 0.0, 0.0])
    shot = bridge.ok("photo_studio", names=["crate"], setting="room", floor="old_pine")
    floor = bpy.data.objects["studio_floor"]
    slots = [slot.material.name for slot in floor.material_slots]
    nails = [polygon for polygon in floor.data.polygons if slots[polygon.material_index] == "studio_floor_nail"]
    radius = floor.data.attributes[KNOT_R].data
    tops = [polygon for polygon in floor.data.polygons if polygon.normal.z > 0.99 and polygon.area > 0.05 and slots[polygon.material_index] == "studio_floor_finish"]
    knotted = [polygon for polygon in tops if radius[polygon.index].value > 0.0]
    board_length = sum(np.ptp([floor.data.vertices[index].co @ Vector((1.0, 0.0, 0.0)) for index in polygon.vertices]) for polygon in tops)
    assert 0.4 * board_length * OLD_FEATURES["old_pine"]["knots"] < len(knotted) * 2.0 < 3.0 * board_length * OLD_FEATURES["old_pine"]["knots"]
    expected = 2.0 * board_length / OLD_FEATURES["old_pine"]["nails"]
    assert 0.6 * expected < len(nails) < 1.3 * expected, (len(nails), expected)
    spacing = OLD_FEATURES["old_pine"]["nails"]
    phase = np.array([polygon.center.x for polygon in nails]) / spacing
    assert np.abs(phase - np.round(phase)).max() < 0.01
    wall = bpy.data.objects["studio_wall"].material_slots[0].material
    scales = [node.inputs["Scale"].default_value for node in wall.node_tree.nodes if node.bl_idname == "ShaderNodeTexNoise"]
    assert any(abs(value - PLASTER_WAVE) < 1e-5 for value in scales), scales
    assert "plaster" in shot["set"]["report"]["sources"]


def test_the_room_is_lived_in_and_metered_brighter_than_the_dark_studio(bridge):
    bridge.ok("new_scene")
    box(bridge, "crate", [0.5, 0.4, 0.45], [0.0, 0.0, 0.0])
    paper = bridge.ok("photo_studio", names=["crate"])
    paper_world = bpy.context.scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value
    room = bridge.ok("photo_studio", names=["crate"], setting="room", floor="walnut", wall_color=[0.5, 0.45, 0.4])
    room_world = bpy.context.scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value
    assert room_world > paper_world * 2.0
    assert room["grey_card"]["illuminance_lux"] > 0.0 and math.isfinite(room["grey_card"]["exposure"])
    assert "studio_rim" not in bpy.data.objects and "studio_sweep" not in bpy.data.objects
    wall = bpy.data.objects["studio_wall"].material_slots[0].material
    floor = bpy.data.objects["studio_floor"].material_slots[0].material
    skirting = bpy.data.objects["studio_skirting"].material_slots[0].material
    assert layers_of(wall) and layers_of(floor) and layers_of(skirting)
    assert room["distance"] == paper["distance"] and room["set"]["report"]["floor"] == "walnut"


def test_paper_stays_the_default_and_replaces_a_room(bridge):
    bridge.ok("new_scene")
    box(bridge, "crate", [0.5, 0.4, 0.45], [0.0, 0.0, 0.0])
    first = bridge.ok("photo_studio", setting="room")
    again = bridge.ok("photo_studio", setting="room")
    assert again["distance"] == first["distance"] and set(PARTS) <= set(again["replaced"])
    shot = bridge.ok("photo_studio")
    assert shot["set"]["report"]["setting"] == "paper" and shot["set"]["parts"] == ["studio_sweep"]
    assert not any(bpy.data.objects.get(part) for part in PARTS) and "studio_rim" in bpy.data.objects
    assert shot["distance"] == first["distance"]


if __name__ == "__main__":
    run(globals())
