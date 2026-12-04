import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from harness import run
from blendworks_bridge.core.topology import manifold_report
from blendworks_bridge.packs.products.wood_grain import frame_of
from blendworks_bridge.packs.products.wood_use import aged
from test_cad_check import box
from test_cad_scene import built

CONTACT = {"kind": "body", "point": [0.1, -0.3, 0.4], "radius": 0.15, "per_day": 6.0, "facing": [0.0, -1.0, 0.0]}
FRONT_Y = -0.22
LINE = [(x, FRONT_Y, z) for z in (0.3, 0.4, 0.5) for x in numpy.linspace(-0.3, 0.3, 61)]
MOST_MISMATCH = 0.08


def chest_front(bridge):
    boxes = [box([-0.4, -0.25, 0.0], [-0.33, 0.25, 0.7], "stile_l", "wood"), box([0.33, -0.25, 0.0], [0.4, 0.25, 0.7], "stile_r", "wood"),
             box([-0.33, FRONT_Y, 0.2], [0.0, -0.2, 0.6], "panel_l", "wood"), box([0.0, FRONT_Y, 0.2], [0.33, -0.2, 0.6], "panel_r", "wood"),
             box([-0.4, -0.25, 0.68], [0.4, 0.25, 0.71], "lid", "wood")]
    built(bridge, boxes)


def written_wear(objects, samples):
    points, triangles, values = [], [], []
    for obj in objects:
        offset = len(points)
        points.extend(tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices)
        values.extend(entry.value for entry in obj.data.attributes["wear"].data)
        for polygon in obj.data.polygons:
            corners = list(polygon.vertices)
            triangles.extend((offset + corners[0], offset + a, offset + b) for a, b in zip(corners[1:-1], corners[2:]))
    tree = BVHTree.FromPolygons([Vector(point) for point in points], triangles)
    points, values = numpy.array(points), numpy.array(values)
    out = []
    for sample in samples:
        _, _, index, _ = tree.find_nearest(Vector(sample))
        corners = points[list(triangles[index])]
        weights = numpy.linalg.lstsq(numpy.vstack([corners.T, numpy.ones(3)]), numpy.append(sample, 1.0), rcond=None)[0]
        out.append(float(weights @ values[list(triangles[index])]))
    return numpy.array(out)


def test_contact_wear_on_tessellated_cad_panels_follows_its_dose_without_steps(bridge):
    chest_front(bridge)
    bridge.ok("wood_age", names=["piece"], contacts=[CONTACT], only_given=True, dents=False, years=30.0)
    panels = [bpy.data.objects["piece_panel_l"], bpy.data.objects["piece_panel_r"]]
    floor_z = min(min((obj.matrix_world @ vertex.co).z for vertex in obj.data.vertices) for obj in bpy.data.objects["piece"].children)
    samples = numpy.array(LINE)
    normals = numpy.tile([0.0, -1.0, 0.0], (len(samples), 1))
    frame = frame_of(panels[0])
    expected = aged(samples, normals, [CONTACT], {}, 30.0, floor_z, frame["species"], frame.get("finish", "oil"), ([], [])).wear
    found = written_wear(panels, samples)
    assert expected.max() > 0.5, expected.max()
    assert numpy.abs(found - expected).max() <= MOST_MISMATCH, numpy.round(numpy.abs(found - expected), 3).max()
    for panel in panels:
        bm = bmesh.new()
        bm.from_mesh(panel.data)
        assert manifold_report(bm)["manifold"] and all(len(face.verts) == 3 for face in bm.faces), panel.name
        bm.free()


if __name__ == "__main__":
    run(globals())
