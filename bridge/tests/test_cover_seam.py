import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy
import numpy

from blendworks_bridge.packs.vegetation import leaf_optics
from blendworks_bridge.packs.vegetation.cover_far import far_look
from blendworks_bridge.packs.vegetation.cover_far_shading import FAR_COLOUR, FAR_MIX
from blendworks_bridge.packs.vegetation.cover_populations import resolved_populations
from cover_helpers import attribute_of, make_plane, points_of
from land_helpers import region
from seam_helpers import contrast, frame, seam_bands, seam_scene, seam_verdict

GRASS = {"name": "grass", "element": "grass", "density": 30.0, "variants": 1, "form": "cards"}
SPARSE = {"name": "flowers", "element": "flower", "density": 12.0, "variants": 1, "form": "cards"}
STRIP = 60.0
BIN = 4.0
NEAR = 12.0
HIGH = 6.0
EDGE_SHARE = 0.15
STEADY = 1.25
LARGEST_DROP = 0.35
FAR_HUE = 0.1
SETTLED = 0.05


def strip_cover(bridge, **extra):
    """Sparse flowers, whose elements seldom hide each other so their count is their cover, on a strip STRIP metres long
    seen from a camera at its near end: instances per square metre in bins along it, as a share of the full density,
    over its middle third."""
    bridge.ok("add_primitive", type="plane", name="Strip", size=STRIP, location=[0.0, STRIP / 2.0, 0.0])
    for cuts in (9, 3):
        bridge.ok("subdivide", name="Strip", cuts=cuts)
    bridge.ok("add_camera", name="Eye", location=[0.0, -1.0, HIGH], target=[0.0, STRIP, 0.0], lens=35.0)
    bridge.ok("ground_cover", target="Strip", populations=[SPARSE], camera="Eye", near=NEAR, budget=2_000_000, seed=2, **extra)
    points = points_of("GroundCover_flowers")
    middle = points[numpy.abs(points[:, 0]) < STRIP / 6.0]
    edges = numpy.arange(0.0, STRIP + 1e-6, BIN)
    counts, _ = numpy.histogram(middle[:, 1], bins=edges)
    shares = counts / (BIN * STRIP / 3.0) / SPARSE["density"]
    bridge.ok("new_scene")
    return shares


def test_cover_density_falls_smoothly_with_distance_and_fades_out_at_the_edge(bridge):
    shares = strip_cover(bridge)
    peak = int(numpy.argmax(shares))
    assert 0.8 < shares[peak] < 1.2 and peak <= NEAR / BIN, shares.round(4).tolist()
    falling = shares[peak:]
    assert all(later <= earlier * STEADY + 0.01 for earlier, later in zip(falling, falling[1:])), shares.round(4).tolist()
    shown = falling[falling > 0.05 * shares[peak]]
    assert all(later >= earlier * LARGEST_DROP for earlier, later in zip(shown, shown[1:])), shares.round(4).tolist()
    assert shares[-1] < EDGE_SHARE * shares[-4], shares.round(4).tolist()
    hard = strip_cover(bridge, edge_fade=0.0)
    assert hard[-1] >= EDGE_SHARE * hard[-4], hard.round(4).tolist()


def populations_for(args):
    return resolved_populations(dict({"density_scale": 1.0}, **args))[0]


def test_far_ground_takes_the_look_of_the_cover_classes(bridge):
    make_plane(bridge, size=8.0, cuts=8)
    bridge.ok("material_procedural", name="Soil", soil={})
    bridge.ok("assign_material", name="Ground", material="Soil")
    green = dict(GRASS, params={"dry_tips": 0.0})
    first = bridge.ok("ground_cover", target="Ground", populations=[green], seed=1)["far"]
    expected, roughness = far_look(populations_for({"populations": [green]}), [1.0])
    assert numpy.allclose(first["colour"], expected, atol=1e-6) and abs(first["roughness"] - roughness) < 1e-6
    assert numpy.allclose(first["colour"], leaf_optics.canopy_colour("grass"), atol=1e-6)
    tree = bpy.data.materials["Soil"].node_tree
    assert numpy.allclose(list(tree.nodes[FAR_COLOUR].outputs[0].default_value)[:3], expected, atol=1e-6)
    straw = dict(GRASS, params={"dry_tips": 1.0, "dry_length": [0.8, 1.0]})
    second = bridge.ok("ground_cover", target="Ground", name="Straw", populations=[straw], seed=1)["far"]
    assert second["colour"][0] > 2.0 * first["colour"][0] and second["colour"][0] > second["colour"][2]
    assert numpy.allclose(list(tree.nodes[FAR_COLOUR].outputs[0].default_value)[:3], second["colour"], atol=1e-6)
    assert bridge.ok("ground_cover", target="Ground", name="Plain", populations=[GRASS], seed=1, far_cover=False).get("far") is None


def test_distant_land_continues_the_far_cover_in_either_order(bridge):
    for order in ("cover first", "land first"):
        bridge.ok("new_scene")
        region(bridge)
        bridge.ok("material_procedural", name="ground", grass_ground={"density": 0.7})
        bridge.ok("assign_material", name="land", material="ground")
        bridge.ok("add_camera", name="Eye", location=[0.0, -140.0, 6.0], target=[0.0, 200.0, 0.0], lens=30.0)
        steps = [("ground_cover", {"target": "land", "populations": [GRASS], "camera": "Eye", "near": 20.0, "budget": 200_000, "seed": 3}),
                 ("distant_land", {"terrain": ["land"], "detail": 16, "behind": 1.0})]
        results = dict((name, bridge.ok(name, **args)) for name, args in (steps if order == "cover first" else steps[::-1]))
        land = bpy.data.materials[results["distant_land"]["material"]].node_tree
        assert FAR_MIX in land.nodes, order
        colour = results["ground_cover"]["far"]["colour"]
        assert numpy.allclose(list(land.nodes[FAR_COLOUR].outputs[0].default_value)[:3], colour, atol=1e-5), order
        assert "cover_near" not in bpy.data.objects["DistantLand"].data.attributes
        near = attribute_of("land", "cover_near")
        points = points_of("land")
        edge = (points[:, 1] > 149.0) & (numpy.abs(points[:, 0]) < 100.0)
        assert numpy.abs(near[edge]).max() < 0.05, (order, numpy.abs(near[edge]).max())
        assert results["ground_cover"]["far"]["calibration"]["step_after"] <= SETTLED, results["ground_cover"]["far"]


def test_near_and_far_ground_read_as_one_across_the_end_of_the_cover(bridge):
    cover = seam_scene(bridge)
    assert cover["far"]["calibration"]["step_after"] <= SETTLED, cover["far"]
    for shading in ("shaded", "clay"):
        bands = seam_bands(frame(bridge, f"seam_{shading}.exr", shading))
        across, same = seam_verdict(bands)
        assert across[0] <= same[0] and across[1] <= same[1], (shading, across, same)
        if shading == "shaded":
            assert contrast(bands["whole"], bands["beyond"])[1] <= FAR_HUE, bands
    bridge.ok("new_scene")
    seam_scene(bridge, edge_fade=0.0)
    across, same = seam_verdict(seam_bands(frame(bridge, "seam_hard.exr", "shaded")))
    assert across[0] > same[0] or across[1] > same[1], (across, same)
    bridge.ok("new_scene")
    seam_scene(bridge, far_cover=False)
    assert contrast(*[seam_bands(frame(bridge, "seam_bare.exr", "shaded"))[name] for name in ("whole", "beyond")])[1] > FAR_HUE


if __name__ == "__main__":
    run(globals())
