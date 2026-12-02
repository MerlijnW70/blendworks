import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from harness import run

from land_helpers import region
from blendworks_bridge.packs.terrain import land_rings


def land_seen_through(bridge, lens):
    name = region(bridge)
    bridge.ok("add_camera", name="eye", location=[0.0, -120.0, 25.0], target=[0.0, 400.0, 10.0], lens=lens)
    return bridge.ok("distant_land", terrain=[name], distance=80000.0, seed=1, camera="eye")


def test_a_longer_lens_with_finer_pixels_gets_more_triangles(bridge):
    wide = land_seen_through(bridge, 24.0)
    bridge.ok("delete", names=[wide["name"], "eye", "land"])
    tele = land_seen_through(bridge, 70.0)
    assert tele["triangles"] > wide["triangles"], (tele["triangles"], wide["triangles"])
    assert wide["border"]["within"] and tele["border"]["within"]


def test_radial_loops_stand_as_far_apart_as_the_footprint_allows(bridge):
    rect = land_rings.Rect((-150.0, -150.0), (150.0, 150.0))
    dense = land_rings.ring_loops(rect, 80000.0, 128)
    sparse = land_rings.ring_loops(rect, 80000.0, 128, radial=0.03)
    assert len(sparse) < len(dense)
    for offset, spacing, reach in sparse:
        assert reach >= spacing and reach <= max(spacing, 0.03 * (offset + rect.rho0) * 2.0)
    assert [loop[:2] for loop in dense] == [(offset, spacing) for offset, spacing, _ in dense]
    assert land_rings.estimate_triangles(rect, 400, 80000.0, 128, radial=0.03) < land_rings.estimate_triangles(rect, 400, 80000.0, 128)


run(globals())
