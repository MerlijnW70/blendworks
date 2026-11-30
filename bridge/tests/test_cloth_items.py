import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from cloth_helpers import points_of, signed_distances

from blendworks_bridge.packs.textiles import cloth_finish, cloth_hanging, cloth_items

COARSE = 0.04


def box(bridge, name, centre, size):
    bridge.ok("add_primitive", type="cube", name=name, size=1.0, location=centre)
    bridge.ok("transform", name=name, scale=size)
    bridge.ok("apply_transform", name=name, scale=True)


def test_a_tablecloth_takes_the_product_size_that_drops_nearest_25_cm(bridge):
    box(bridge, "Top", [0.0, 0.0, 0.74], [1.5, 0.9, 0.04])
    result = bridge.ok("cloth_item", name="Cloth", tablecloth={"table": "Top"}, fabric="linen", spacing=COARSE, age=0.0)
    assert result["kind"] == "tablecloth" and result["product"] == "60x84", result
    width, depth = result["size"]
    assert abs(width - 84 * 0.0254) < 1e-6 and abs(depth - 60 * 0.0254) < 1e-6
    assert result["closed"] and result["energy"] < result["energy_threshold"]
    points = points_of("Cloth")
    assert points[:, 2].min() < 0.74 - 0.15 and points[:, 2].max() < 0.8, (points[:, 2].min(), points[:, 2].max())
    assert signed_distances("Top", points).min() > 0.0


def test_storage_creases_and_uneven_hems_come_with_age(bridge):
    rest = numpy.column_stack([numpy.linspace(-0.5, 0.5, 101), numpy.full(101, 0.13)])
    assert numpy.abs(cloth_items.storage_creases(rest, 1.0, 1.0, 0.0)).max() == 0.0
    ridge = cloth_items.storage_creases(rest, 1.0, 1.0, 0.01)
    assert abs(ridge[50]) > 0.009 and abs(ridge[10]) < 1e-4, (ridge[50], ridge[10])
    box(bridge, "Top", [0.0, 0.0, 0.74], [1.5, 0.9, 0.04])
    heights = {}
    for age in (0.0, 1.0):
        name = f"Cloth{int(age)}"
        bridge.ok("cloth_item", name=name, tablecloth={"table": "Top", "product": "60x84"}, fabric="linen", spacing=COARSE, age=age, seed=2)
        points = points_of(name)
        hem = points[points[:, 2] < points[:, 2].min() + 0.03]
        heights[age] = numpy.ptp(hem[:, 2])
        bpy.data.objects.remove(bpy.data.objects[name])
    assert heights[1.0] > heights[0.0], heights


def test_a_cushion_is_a_closed_filled_cover_with_piping_and_a_dent(bridge):
    box(bridge, "Seat", [0.0, 0.0, 0.2], [1.0, 1.0, 0.4])
    tops = {}
    for name, dent in (("Plain", 0.0), ("Cushion", 0.04)):
        result = bridge.ok("cloth_item", name=name, cushion={"location": [0.0, 0.0, 0.5], "colliders": ["Seat"], "dent": dent},
                           fabric="cotton", spacing=0.025)
        assert result["kind"] == "cushion" and result["closed"] and result["dent"] == dent, result
        points = points_of(name)
        assert 0.08 < numpy.ptp(points[:, 2]) < 0.25, numpy.ptp(points[:, 2])
        assert signed_distances("Seat", points).min() > 0.0
        tops[name] = points[numpy.hypot(points[:, 0], points[:, 1]) < 0.08][:, 2].max()
        bpy.data.objects[name].hide_set(True)
        bpy.data.objects.remove(bpy.data.objects[name])
    assert tops["Cushion"] < tops["Plain"] - 0.02, tops


def test_a_curtain_hangs_from_its_rod_in_ripple_folds_to_its_drop(bridge):
    box(bridge, "Floor", [0.0, 0.0, -0.05], [4.0, 4.0, 0.1])
    result = bridge.ok("cloth_item", name="Curtain", curtain={"start": [-0.4, 0.0, 2.6], "end": [0.4, 0.0, 2.6], "drop": "96", "colliders": ["Floor"]},
                       fabric="linen", spacing=COARSE, age=0.0)
    assert result["kind"] == "curtain" and result["hooks"] >= 10 and result["rod"] == "Curtain_rod", result
    assert abs(result["flat_width"] - 1.6) < 1e-6
    points = points_of("Curtain")
    assert points[:, 2].max() < 2.6 and points[:, 2].max() > 2.5
    assert abs(points[:, 2].min() - (2.6 - cloth_hanging.RING_DROP - 96 * 0.0254)) < 0.12, points[:, 2].min()
    assert numpy.ptp(points[:, 0]) < 0.95 and numpy.ptp(points[:, 1]) > 0.04, numpy.ptp(points, axis=0)
    rod = bpy.data.objects["Curtain_rod"]
    assert abs(rod.dimensions.z - 1.0) < 1e-3


def test_a_rug_lies_flat_with_its_corners_curling_a_little(bridge):
    box(bridge, "Floor", [0.0, 0.0, -0.05], [4.0, 4.0, 0.1])
    result = bridge.ok("cloth_item", name="Rug", rug={"location": [0.0, 0.0, 0.0], "size": "120x170", "colliders": ["Floor"], "curl": 0.12},
                       fabric="wool", spacing=0.05, age=0.35)
    assert result["kind"] == "rug" and result["curl"] == 0.12 and result["thickness"] == 0.011, result
    points = points_of("Rug")
    middle = points[numpy.hypot(points[:, 0], points[:, 1]) < 0.3]
    corners = points[(numpy.abs(points[:, 0]) > 0.55) & (numpy.abs(points[:, 1]) > 0.8)]
    assert middle[:, 2].max() < 0.02, middle[:, 2].max()
    assert corners[:, 2].max() > middle[:, 2].max() + 0.004, (corners[:, 2].max(), middle[:, 2].max())
    assert corners[:, 2].max() < 0.08
    assert signed_distances("Floor", points).min() > 0.0


def test_a_throw_hangs_over_a_chair_back_folded_or_tossed(bridge):
    box(bridge, "Seat", [0.0, 0.0, 0.45], [0.44, 0.44, 0.04])
    box(bridge, "Back", [0.0, -0.2, 0.76], [0.42, 0.035, 0.58])
    result = bridge.ok("cloth_item", name="Throw", throw={"location": [0.0, -0.2, 1.12], "heading": 90.0, "colliders": ["Seat", "Back"]},
                       fabric="fleece", spacing=0.035, age=0.0, seconds=10.0)
    assert result["kind"] == "throw" and result["folded"] and result["size"] == [0.635, 1.52], result
    points = points_of("Throw")
    assert points[:, 1].min() < -0.25 and points[:, 1].max() > -0.15, (points[:, 1].min(), points[:, 1].max())
    assert points[:, 2].max() < 1.12 and points[:, 2].min() < 0.8
    assert min(signed_distances(name, points).min() for name in ("Seat", "Back")) > 0.0
    assert cloth_finish.is_closed(bpy.data.objects["Throw"].data)


run(globals())
