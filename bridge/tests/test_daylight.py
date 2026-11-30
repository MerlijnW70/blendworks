"""Daylight in rooms: a sky portal over every window, the illuminance measured on the reference plane growing with the
window, the sun counted only where it falls, and the scene exposure set from the measured interior illuminance."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import json
import math

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from harness import run

from blendworks_bridge.packs.render import camera_exposure
from blendworks_bridge.packs.interiors import interior_daylight, interior_trace
from blendworks_bridge.packs.sky import sky_sun
from blendworks_bridge.packs.liquids.liquid_light import scene_unit

PLANS = [{"name": "Living", "plan": [[0.0, 0.0], [5.0, 0.0], [5.0, 4.0], [0.0, 4.0]]},
         {"name": "Hall", "plan": [[5.0, 0.0], [7.0, 0.0], [7.0, 4.0], [5.0, 4.0]]}]


def lit_house(bridge, width=1.2, sun=30.0, exposure="set"):
    openings = [{"name": "w", "at": [2.5, 0.0], "width": width}, {"name": "v", "at": [6.0, 4.0], "width": 0.8},
                {"name": "d", "kind": "door", "at": [5.0, 2.0]}]
    bridge.ok("room", rooms=PLANS, openings=openings)
    bridge.ok("window", walls="House_walls", opening="w")
    bridge.ok("sky", sun={"elevation": sun, "azimuth": 180.0})
    return bridge.ok("daylight", walls="House_walls", rays=64, grid=0.6, exposure=exposure)


def test_sky_portals_cover_every_window(bridge):
    result = lit_house(bridge)
    assert sorted(result["portals"]) == ["House_walls_portal_v", "House_walls_portal_w"], result["portals"]
    for name, centre, width, facing in (("w", (2.5, 0.0), 1.2, (0.0, 1.0)), ("v", (6.0, 4.0), 0.8, (0.0, -1.0))):
        portal = bpy.data.objects[f"House_walls_portal_{name}"]
        light = portal.data
        assert light.type == "AREA" and light.cycles.is_portal
        assert light.size >= width - 1e-6 and light.size_y >= 1.35 - 1e-6
        emits = portal.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
        assert emits.dot(Vector((*facing, 0.0))) > 0.99, (name, emits)
        location = portal.matrix_world.translation
        assert abs(location.x - centre[0]) < 1e-6 and abs(location.z - (0.9 + 1.35 / 2.0)) < 1e-6
        assert abs(location.y - centre[1]) <= 0.15 + 0.02


def test_illuminance_grows_with_the_window(bridge):
    small = lit_house(bridge, width=0.6)["rooms"]["Living"]
    bridge.ok("new_scene")
    large = lit_house(bridge, width=2.4)["rooms"]["Living"]
    assert large["median"] > small["median"] * 1.5, (small, large)
    assert 0.0 < large["sunlit_share"] < 0.5 and large["daylight_factor"] > small["daylight_factor"]


def test_exposure_is_set_from_the_measured_interior_illuminance(bridge):
    result = lit_house(bridge)
    living = result["rooms"]["Living"]
    pull = interior_daylight.highlight_pull(living["median"], living["sun_patch"])
    assert abs(result["exposure"]["highlight_pull"] - pull) < 1e-3
    expected = camera_exposure.incident_exposure(living["median"] / scene_unit()) - pull
    assert result["exposure"]["room"] == "Living"
    assert abs(result["exposure"]["value"] - expected) < 1e-3, (result["exposure"], expected)
    assert abs(bpy.context.scene.view_settings.exposure - expected) < 1e-3
    assert not camera_exposure.exposure_is_auto(bpy.context.scene)
    assert 20.0 < living["median"] < 5000.0, living


class Context:
    scene = property(lambda self: bpy.context.scene)

    def depsgraph(self):
        return bpy.context.evaluated_depsgraph_get()


def test_dust_glints_only_in_the_sun_shaft_and_the_beam_stays_faint(bridge):
    openings = [{"name": "east", "at": [3.0, 1.5], "width": 1.0}]
    bridge.ok("room", rooms=[{"name": "Den", "plan": [[0.0, 0.0], [3.0, 0.0], [3.0, 3.0], [0.0, 3.0]]}], openings=openings, age=0.8)
    bridge.ok("window", walls="House_walls", opening="east")
    bridge.ok("sky", sun={"elevation": 25.0, "azimuth": 100.0})
    result = bridge.ok("daylight", walls="House_walls", rays=32, grid=0.8, seed=4)
    dust = result["dust"]
    assert dust["shafts"] == 1 and dust["specks"] > 20, dust
    assert dust["beam"]["contrast_loss_per_5m"] < 0.02, dust
    specks = bpy.data.objects[dust["specks_object"]]
    shading = specks.material_slots[0].material.node_tree.nodes
    assert any(node.type == "BSDF_TRANSLUCENT" for node in shading), "backlit specks would show as dark dots"
    colours = [list(node.inputs["Color"].default_value)[:3] for node in shading if "Color" in node.inputs and not node.inputs["Color"].is_linked]
    assert colours and min(min(colour) for colour in colours) >= 0.7, colours
    assert any(node.type == "BSDF_TRANSPARENT" for node in shading), "specks must let light past, not block it"
    sun = Vector(sky_sun.direction(25.0, 100.0))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hidden = [bpy.data.objects[dust["specks_object"]], bpy.data.objects[dust["beam"]["object"]]]
    for obj in hidden:
        obj.hide_set(True)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    centres = {}
    for vertex in specks.data.vertices:
        centres.setdefault(round(vertex.co.z, 3), vertex.co.copy())
    record = json.loads(bpy.data.objects["House_walls"]["blendworks_room_shell"])
    tracer = interior_trace.Tracer(Context(), record)
    lit = [tracer.trace(centre + sun * 0.003, sun)[0] for centre in list(centres.values())[:40]]
    for obj in hidden:
        obj.hide_set(False)
    assert lit and all(lit), lit.count(False)
    assert not any(tracer.near_surface(centre, 0.004) for centre in centres.values()), "a speck sits on a surface"
    none = bridge.ok("daylight", walls="House_walls", rays=32, grid=0.8, dust=0.0)
    assert none["dust"]["specks"] == 0 and "House_walls_sun_specks" not in bpy.data.objects


def test_interior_camera_keeps_verticals_vertical(bridge):
    bridge.ok("room", rooms=[{"name": "Hall", "plan": [[0.0, 0.0], [2.0, 0.0], [2.0, 6.0], [0.0, 6.0]]}], openings=[{"name": "w", "at": [1.0, 6.0]}])
    bridge.ok("sky", sun={"elevation": 30.0, "azimuth": 10.0})
    bridge.ok("add_camera", name="Eye", location=[1.6, 0.4, 1.6], target=[0.3, 4.5, 0.6], lens=20.0)
    aimed = world_to_camera_view(bpy.context.scene, bpy.data.objects["Eye"], Vector((0.3, 4.5, 0.6)))
    result = bridge.ok("daylight", walls="House_walls", rays=16, grid=1.0, dust=0.0, camera="Eye")
    assert abs(result["camera"]["pitch_removed"]) > 5.0, result["camera"]
    camera = bpy.data.objects["Eye"]
    scene = bpy.context.scene
    for corner in ((0.05, 5.85), (1.95, 5.85), (0.05, 3.0)):
        low = world_to_camera_view(scene, camera, Vector((corner[0], corner[1], 0.1)))
        high = world_to_camera_view(scene, camera, Vector((corner[0], corner[1], 2.5)))
        aspect = scene.render.resolution_x / scene.render.resolution_y
        lean = math.degrees(math.atan2((high.x - low.x) * aspect, high.y - low.y))
        assert abs(lean) < 0.5, (corner, lean)
    kept = world_to_camera_view(scene, camera, Vector((0.3, 4.5, 0.6)))
    assert abs(kept.y - aimed.y) < 0.03 and abs(kept.x - aimed.x) < 0.03, (aimed, kept)


def test_buildings_across_the_way_cut_the_reflected_light(bridge):
    open_sky = lit_house(bridge)["rooms"]["Living"]
    bridge.ok("add_primitive", type="cube", name="Block", size=1.0, location=[2.5, -12.0, 3.0])
    bridge.ok("transform", name="Block", scale=[20.0, 2.0, 6.0])
    blocked = bridge.ok("daylight", walls="House_walls", rays=64, grid=0.6)["rooms"]["Living"]
    assert open_sky["sky_coefficient"] == 39.0 and blocked["sky_coefficient"] < 33.0, (open_sky["sky_coefficient"], blocked["sky_coefficient"])
    assert blocked["reflected"] < open_sky["reflected"] and blocked["median"] < open_sky["median"]


def test_haze_volumes_around_the_house_do_not_block_the_sky(bridge):
    clear = lit_house(bridge)["rooms"]["Living"]
    bridge.ok("add_primitive", type="cube", name="Haze", size=1.0, location=[3.5, 2.0, 2.0])
    bridge.ok("transform", name="Haze", scale=[12.0, 10.0, 6.0])
    bridge.ok("apply_transform", name="Haze", location=True, scale=True)
    haze = bpy.data.materials.new("Haze")
    haze.use_nodes = True
    nodes = haze.node_tree.nodes
    nodes.remove(nodes["Principled BSDF"])
    scatter = nodes.new("ShaderNodeVolumeScatter")
    haze.node_tree.links.new(scatter.outputs[0], nodes["Material Output"].inputs["Volume"])
    bpy.data.objects["Haze"].data.materials.append(haze)
    hazy = bridge.ok("daylight", walls="House_walls", rays=64, grid=0.6)["rooms"]["Living"]
    assert abs(hazy["median"] - clear["median"]) < 0.02 * clear["median"], (clear["median"], hazy["median"])
    box = bpy.data.objects["Haze"]
    tree = BVHTree.FromObject(box, bpy.context.evaluated_depsgraph_get())
    crossings, start = 0, Vector((2.5, 2.0, 1.2))
    while True:
        location, _, _, _ = tree.ray_cast(start, Vector((0.0, 0.0, 1.0)))
        if location is None:
            break
        crossings += 1
        start = location + Vector((0.0, 0.0, 1e-4))
    assert crossings % 2 == 0, "the outdoor haze still fills the room"


def test_daylight_needs_a_sky(bridge):
    bridge.ok("room", rooms=PLANS, openings=[{"name": "w", "at": [2.5, 0.0]}])
    bridge.refuse("daylight", "bad_args", walls="House_walls")


run(globals())
