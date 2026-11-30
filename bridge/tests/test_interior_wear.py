"""Wear sits where use puts it, in any room: no scuffs on walls nothing stands against, skirting marks short, horizontal
and gathered at doorways and furniture, pane dirt only at the pane edges, and the measured light following the room's
own surfaces. Checked on an L-shaped room unlike the example's."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.interiors import floor_materials, interior_masks

LUMA = numpy.array([0.2126, 0.7152, 0.0722])
ALBEDO_FLOOR = 0.3
L_ROOM = [{"name": "Study", "plan": [[0.0, 0.0], [4.0, 0.0], [4.0, 2.5], [2.2, 2.5], [2.2, 5.0], [0.0, 5.0]]}]
OPENINGS = [{"name": "door", "kind": "door", "at": [1.1, 5.0]}, {"name": "window", "at": [4.0, 1.25], "width": 1.0}]


def study(bridge, age=0.6):
    bridge.ok("room", rooms=L_ROOM, openings=OPENINGS, age=age)
    return "House_walls"


def distance_centres(material):
    return [list(node.inputs[1].default_value) for node in material.node_tree.nodes
            if node.type == "VECT_MATH" and node.operation == "DISTANCE" and not node.inputs[1].is_linked]


def scaled_vectors(material):
    return [list(node.inputs[1].default_value) for node in material.node_tree.nodes
            if node.type == "VECT_MATH" and node.operation == "MULTIPLY" and not node.inputs[1].is_linked]


def test_walls_get_no_furniture_scuffs_where_nothing_stands(bridge):
    walls = study(bridge)
    bridge.ok("wall_finish", walls=walls, room="Study")
    empty = bpy.data.materials["Study_wall"]
    assert not distance_centres(empty), "an empty room's walls carry scuffs at furniture height"
    bridge.ok("add_primitive", type="cube", name="Desk", size=0.5, location=[3.4, 0.6, 0.4])
    bridge.ok("wall_finish", walls=walls, room="Study", furniture=["Desk"])
    centres = distance_centres(bpy.data.materials["Study_wall"])
    assert any(math.dist(centre[:2], (3.4, 0.6)) < 1e-4 for centre in centres), centres


def test_skirting_marks_are_short_horizontal_and_at_contacts(bridge):
    walls = study(bridge)
    bridge.ok("add_primitive", type="cube", name="Chair", size=0.4, location=[1.0, 1.0, 0.2])
    bridge.ok("trim", walls=walls, room="Study", furniture=["Chair"])
    material = bpy.data.materials["Study_trim"]
    stretches = [vector for vector in scaled_vectors(material) if vector[2] > 0.0 and vector[0] > 0.0]
    assert any(vector[2] >= 10.0 * vector[0] and vector[0] == vector[1] for vector in stretches), ("no short horizontal marks", stretches)
    centres = distance_centres(material)
    door_sides = [(1.1 - 0.885 / 2.0 - 0.2, 5.0), (1.1 + 0.885 / 2.0 + 0.2, 5.0)]
    for point in door_sides + [(1.0, 1.0)]:
        assert any(math.dist(centre[:2], point) < 1e-3 for centre in centres), (point, centres)
    bridge.ok("trim", walls=walls, room="Study", age=0.0)
    assert not distance_centres(bpy.data.materials["Study_trim"]), "a new room's skirting is marked"


def test_pane_dirt_stays_at_the_edges(bridge):
    walls = study(bridge)
    result = bridge.ok("window", walls=walls, opening="window")
    glass = bpy.data.materials[result["glass"]]
    reaches = [node.inputs["From Max"].default_value for node in glass.node_tree.nodes
               if node.type == "MAP_RANGE" and node.interpolation_type == "SMOOTHSTEP" and node.inputs["Value"].is_linked
               and node.inputs["Value"].links[0].from_node.type == "MATH" and node.inputs["Value"].links[0].from_node.operation == "MINIMUM"]
    assert reaches and max(reaches) <= 0.1, reaches
    strengths = [node.inputs[1].default_value for node in glass.node_tree.nodes
                 if node.type == "MATH" and node.operation == "MULTIPLY" and node.use_clamp and not node.inputs[1].is_linked]
    assert strengths and max(strengths) <= 0.4, strengths


def test_measured_light_follows_the_room_surfaces(bridge):
    walls = study(bridge)
    bridge.ok("sky", sun={"elevation": 25.0, "azimuth": 90.0})
    dark = bridge.ok("daylight", walls=walls, rays=32, grid=0.8, exposure="keep")["rooms"]["Study"]
    bridge.ok("wall_finish", walls=walls, room="Study", color=[0.9, 0.9, 0.88], age=0.0)
    bridge.ok("material_procedural", name="Study_wall", concrete={"color": [0.05, 0.05, 0.05]})
    darker = bridge.ok("daylight", walls=walls, rays=32, grid=0.8, exposure="keep")["rooms"]["Study"]
    bridge.ok("material_procedural", name="Study_wall", concrete={"color": [0.9, 0.9, 0.88]})
    bright = bridge.ok("daylight", walls=walls, rays=32, grid=0.8, exposure="keep")["rooms"]["Study"]
    assert bright["reflected"] > dark["reflected"] > darker["reflected"], (darker, dark, bright)


def test_walking_wear_dulls_the_lacquer_without_clouding_the_colour(bridge):
    for species, colours in floor_materials.WOODS.items():
        worn = floor_materials.walked_wood(colours, 3)["wood"]
        for key in ("light_color", "dark_color"):
            ratios = [after / before for after, before in zip(worn[key], colours[key])]
            assert max(ratios) <= 1.08 and max(ratios) - min(ratios) < 1e-6, (species, key, ratios)
        assert worn["roughness"] - 0.42 >= 0.3 and worn["seed"] == 3, worn
    walls = study(bridge)
    bridge.ok("floor_finish", walls=walls, room="Study", seed=3)
    material = bpy.data.materials["Study_floor_finish"]
    patches = [node.inputs["Scale"].default_value[0] for node in material.node_tree.nodes if node.type == "MAPPING"]
    cloudy = [scale for scale in patches if 2.0 < scale < 30.0]
    assert patches and not cloudy, ("patches of a few per metre read as smoke on the floor", patches)


def test_walls_carry_no_dark_specks(bridge):
    walls = study(bridge, age=0.9)
    bridge.ok("wall_finish", walls=walls, room="Study", color=[0.75, 0.73, 0.68])
    material = bpy.data.materials["Study_wall"]
    base = float(numpy.dot(list(material.diffuse_color)[:3], LUMA))
    for entry in interior_masks.layers_of(material):
        if entry["kind"] == "wear" and entry["albedo"] is not None:
            assert entry["albedo"] >= 0.9 * base, ("wear darkens a vertical wall", entry, base)
    kinds = {node.type for node in material.node_tree.nodes}
    assert "AMBIENT_OCCLUSION" not in kinds, "ambient occlusion speckles a wall"
    fine = [node.inputs["Scale"].default_value[0] for node in material.node_tree.nodes if node.type == "MAPPING"]
    assert not [scale for scale in fine if 3.0 < scale < 100.0], ("speckled patches on the wall", fine)


def test_wear_never_lays_dark_colour_except_where_hands_and_shoes_touch(bridge):
    walls = study(bridge, age=0.9)
    bridge.ok("add_primitive", type="cube", name="Desk", size=0.5, location=[3.4, 0.6, 0.4])
    bridge.ok("window", walls=walls, opening="window")
    bridge.ok("door", walls=walls, opening="door")
    bridge.ok("floor_finish", walls=walls, room="Study", furniture=["Desk"])
    bridge.ok("wall_finish", walls=walls, room="Study", furniture=["Desk"])
    bridge.ok("trim", walls=walls, room="Study", furniture=["Desk"])
    checked = 0
    for material in bpy.data.materials:
        base = float(numpy.dot(list(material.diffuse_color)[:3], LUMA))
        for entry in interior_masks.layers_of(material):
            if entry["kind"] != "wear" or entry["albedo"] is None:
                continue
            checked += 1
            assert entry["albedo"] >= min(ALBEDO_FLOOR, 0.9 * base), (material.name, entry, base)
    assert checked >= 10, checked


run(globals())
