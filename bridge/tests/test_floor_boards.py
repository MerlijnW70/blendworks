import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from harness import run
from rock_render_helpers import render_passes

CENTRE = (1.5, 1.5)
LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])
JOINT_DARKER = 0.7


def floored(bridge, view, width=0.16):
    bridge.ok("room", rooms=[{"name": "Den", "plan": [[0.0, 0.0], [3.0, 0.0], [3.0, 3.0], [0.0, 3.0]]}], age=0.8)
    bridge.ok("floor_finish", walls="House_walls", room="Den", material="oak", width=width)
    bridge.ok("add_camera", name="Down", location=[CENTRE[0], CENTRE[1], 2.4], rotation=[0.0, 0.0, 0.0], orthographic_scale=view)
    bridge.ok("add_light", type="point", name="Bulb", location=[CENTRE[0], CENTRE[1], 2.2], energy=200.0)


def albedo(bridge, name, pixels):
    render = bpy.context.scene.render
    render.resolution_x = render.resolution_y = pixels
    render.resolution_percentage = 100
    channels = render_passes(bridge.workspace, name, diffuse_color=True, samples=2)
    return numpy.stack([channels[f"Diffuse Color.{axis}"] for axis in "RGB"], axis=-1) @ LUMINANCE


def pixel_of(point, pixels):
    u, v, _ = world_to_camera_view(bpy.context.scene, bpy.data.objects["Down"], Vector(point))
    return int((1.0 - v) * pixels), int(u * pixels)


def boards_across(name, x):
    obj = bpy.data.objects[name]
    mesh = obj.data
    tones = mesh.attributes["board_tone"].data
    found = {}
    for polygon in mesh.polygons:
        if polygon.normal.z > 0.99:
            ys = [(obj.matrix_world @ mesh.vertices[index].co).y for index in polygon.vertices]
            xs = [(obj.matrix_world @ mesh.vertices[index].co).x for index in polygon.vertices]
            if min(xs) < x - 0.05 and max(xs) > x + 0.05:
                found[round(tones[polygon.index].value, 6)] = (min(ys), max(ys))
    return sorted(found.values())


def test_long_joints_between_rows_read_at_a_distance(bridge):
    pixels, view = 400, 0.8
    floored(bridge, view)
    image = albedo(bridge, "joints", pixels)
    ratios = []
    for x in (CENTRE[0] - 0.2, CENTRE[0], CENTRE[0] + 0.2):
        rows = [row for row in boards_across("Den_planks", x) if abs(0.5 * (row[0] + row[1]) - CENTRE[1]) < 0.35]
        for (low_a, high_a), (low_b, high_b) in zip(rows, rows[1:]):
            line, left = pixel_of((x - 0.05, 0.5 * (high_a + low_b), 0.015), pixels)
            _, right = pixel_of((x + 0.05, 0.5 * (high_a + low_b), 0.015), pixels)
            middle, _ = pixel_of((x, 0.5 * (low_b + high_b), 0.015), pixels)
            joint = image[line - 1:line + 2, left:right].mean(axis=1).min()
            ratios.append(float(joint / image[middle - 2:middle + 3, left:right].mean()))
    assert len(ratios) >= 6, ratios
    assert numpy.median(ratios) < JOINT_DARKER, [round(ratio, 3) for ratio in ratios]


def test_furniture_feet_leave_no_dust_ring(bridge):
    pixels = 160
    floored(bridge, 1.6)
    bare = albedo(bridge, "bare", pixels)
    bridge.ok("add_primitive", type="cylinder", name="Leg", radius=0.02, depth=0.4, location=[CENTRE[0], CENTRE[1], 0.2])
    bpy.data.objects["Leg"].visible_camera = False
    with_leg = albedo(bridge, "leg", pixels)
    row, column = pixel_of((CENTRE[0], CENTRE[1], 0.02), pixels)
    ring = (slice(row - 10, row + 11), slice(column - 10, column + 11))
    change = numpy.abs(with_leg[ring] - bare[ring]).mean() / bare[ring].mean()
    assert change < 0.02, change


if __name__ == "__main__":
    run(globals())
