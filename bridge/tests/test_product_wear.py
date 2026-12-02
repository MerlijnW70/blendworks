"""Wear of product materials follows the geometry: paint chips on edges, dust in cavities and on top, fingerprints and
smudges on glossy faces, and metal scratches along their direction."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from texture_stats import gradient_share

from blendworks_bridge.packs.materials.product_wear import DEFAULT_DUST

SIZE = 256
FLAT = 0.99
CHIPPED = 0.3


def baked(bridge, obj, material, channels, size=SIZE):
    bridge.ok("assign_material", name=obj, material=material)
    bridge.ok("bake", names=[obj], channels=channels, size=size, overwrite=True, samples={key: 16 for key in channels}, prefix="Wear",
              device="cpu", margin=0, float_buffer=True, time_limit=600.0)
    return {key: numpy.array(bpy.data.images[f"Wear_{key}"].pixels[:], dtype=numpy.float64).reshape(size, size, 4) for key in channels}


def face_values(obj, image, size=SIZE):
    """The baked value at the UV centre of each face, with the face's world normal."""
    mesh = bpy.data.objects[obj].data
    uv = mesh.uv_layers.active.data
    found = []
    for polygon in mesh.polygons:
        centre = numpy.mean([uv[index].uv[:] for index in polygon.loop_indices], axis=0)
        column, row = min(size - 1, int(centre[0] * size)), min(size - 1, int(centre[1] * size))
        found.append((polygon, image[row, column, :3]))
    return found


def bevelled_box(bridge):
    bridge.ok("add_primitive", type="cube", name="Box", size=0.1)
    bridge.ok("bevel", name="Box", width=0.006, segments=2)
    bridge.ok("uv_smart_project", name="Box")


def is_flat(polygon):
    return max(abs(value) for value in polygon.normal) >= FLAT


def test_paint_chips_down_to_steel_on_the_edges_and_not_on_the_faces(bridge):
    bevelled_box(bridge)
    for wear, expected_edge in ((0.0, False), (0.9, True)):
        bridge.ok("material_procedural", name="Paint", paint={"wear": wear, "substrate": "steel"})
        metallic = baked(bridge, "Box", "Paint", ["metallic"])["metallic"]
        values = face_values("Box", metallic)
        edge = numpy.mean([value[0] for polygon, value in values if not is_flat(polygon)])
        flat = numpy.mean([value[0] for polygon, value in values if is_flat(polygon)])
        assert flat <= 0.02, (wear, flat)
        assert (edge >= CHIPPED) == expected_edge and (expected_edge or edge <= 0.02), (wear, edge)


def test_dust_settles_in_a_concave_corner_and_on_top(bridge):
    strip = [[0, 0, 0], [0.01, 0, 0], [0.2, 0, 0], [0, 0, 0.2], [0.01, 0, 0.2], [0.2, 0, 0.2], [0, 0.01, 0], [0, 0.2, 0], [0, 0.01, 0.2], [0, 0.2, 0.2]]
    faces = [[3, 4, 1, 0], [4, 5, 2, 1], [6, 8, 3, 0], [7, 9, 8, 6]]
    bridge.ok("mesh_from_data", name="Corner", vertices=strip, faces=faces)
    bridge.ok("uv_smart_project", name="Corner")
    bridge.ok("material_procedural", name="Dusty", plastic={"dust": 0.5, "color": [0.05, 0.05, 0.6]})
    colour = baked(bridge, "Corner", "Dusty", ["base_color"])["base_color"]
    values = face_values("Corner", colour)
    near = [value for polygon, value in values if polygon.area < 0.005]
    far = [value for polygon, value in values if polygon.area > 0.005]
    assert len(near) == 2 and len(far) == 2
    assert all(value[0] > value[2] for value in near), near
    assert all(value[2] > 3.0 * value[0] for value in far), far
    bridge.ok("new_scene")
    bridge.ok("add_primitive", type="cube", name="Block", size=0.1)
    bridge.ok("uv_smart_project", name="Block")
    bridge.ok("material_procedural", name="Dusty", plastic={"dust": 0.9, "color": [0.05, 0.05, 0.6]})
    values = face_values("Block", baked(bridge, "Block", "Dusty", ["base_color"])["base_color"])
    top = next(value for polygon, value in values if polygon.normal.z > FLAT)
    bottom = next(value for polygon, value in values if polygon.normal.z < -FLAT)
    assert top[0] > top[2] * 0.5 and bottom[2] > 3.0 * bottom[0], (top, bottom, DEFAULT_DUST)


def test_fingerprints_and_smudges_rough_up_a_glossy_face_with_wear(bridge):
    bridge.ok("add_primitive", type="plane", name="Panel", size=0.3)
    bridge.ok("uv_smart_project", name="Panel")
    shares = []
    for wear in (0.0, 0.8):
        bridge.ok("material_procedural", name="Gloss", plastic={"wear": wear})
        roughness = baked(bridge, "Panel", "Gloss", ["roughness"], size=512)["roughness"][64:-64, 64:-64, 0]
        shares.append(float((roughness > 0.15).mean()))
        if wear == 0.0:
            assert roughness.max() <= 0.07, roughness.max()
    assert shares[0] == 0.0 and 0.05 <= shares[1] <= 0.8, shares


def test_metal_scratches_run_along_their_direction(bridge):
    shares = []
    for rotation in ([0.0, 90.0, 0.0], [0.0, 0.0, 0.0]):
        bridge.ok("new_scene")
        bridge.ok("add_primitive", type="plane", name="Plate", size=0.3, rotation=rotation)
        bridge.ok("apply_transform", name="Plate")
        bridge.ok("uv_smart_project", name="Plate")
        bridge.ok("material_procedural", name="Steel", metal={"metal": "stainless", "finish": "satin", "wear": 0.8, "scratch_direction": "x"})
        roughness = baked(bridge, "Plate", "Steel", ["roughness"], size=512)["roughness"][64:-64, 64:-64, 0]
        shares.append(gradient_share(roughness))
    facing, along = shares
    assert facing <= 0.03 and along >= 0.05 and along >= 5.0 * facing, shares


if __name__ == "__main__":
    run(globals())
