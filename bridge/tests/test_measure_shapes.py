import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run

from blendworks_bridge.packs.measure.measure_walk import narrower_side
from measure_helpers import WOOD, bead_and_cove, canvas, paint, polygon_cover, saved, tube_cover, turned_cover

OUTER_ARC = [[250.0 + 150.0 * math.cos(a), 300.0 - 150.0 * math.sin(a)] for a in numpy.linspace(math.pi, 0.0, 60)]
OUTER = [[100.0, 700.0]] + OUTER_ARC + [[400.0, 700.0]]
INNER = [[160.0, 700.0]] + [[250.0 + 90.0 * math.cos(a), 250.0 - 90.0 * math.sin(a)] for a in numpy.linspace(math.pi, 0.0, 40)] + [[340.0, 700.0]]
OUTER_PX = 400.0 + 400.0 + math.pi * 150.0
TUBE_RADIUS = 14.0
LOOP_M = 0.9


def distance_to(polyline, points):
    polyline = numpy.asarray(polyline)
    out = []
    for point in points:
        best = numpy.inf
        for a, b in zip(polyline, polyline[1:]):
            t = numpy.clip(numpy.dot(point - a, b - a) / numpy.dot(b - a, b - a), 0.0, 1.0)
            best = min(best, float(numpy.linalg.norm(point - a - t * (b - a))))
        out.append(best)
    return numpy.array(out)


def test_a_bent_loop_fused_with_an_inner_loop_keeps_its_own_centre_line_and_section(bridge):
    pixels = canvas(500, 760)
    paint(pixels, tube_cover(pixels, OUTER, TUBE_RADIUS), WOOD)
    paint(pixels, tube_cover(pixels, INNER, TUBE_RADIUS), WOOD)
    image = saved(bridge.workspace, "loop", pixels)
    result = bridge.ok("measure_part", image=image, kind="bent", crop=[70, 120, 430, 720], guide=[[100, 700], [100, 300], [250, 150], [400, 300], [400, 700]],
                       known={"dimension": "length", "metres": LOOP_M, "source": "synthetic loop"})
    scale = result["scale_m_per_px"]
    assert abs(scale - LOOP_M / OUTER_PX) / scale < 0.01
    form = numpy.array(result["wood_bend"]["form"])
    start = numpy.array([100.0, 700.0])
    points = numpy.stack([start[0] + form[:, 0] / scale, start[1] - form[:, 2] / scale], axis=1)
    assert numpy.max(distance_to(OUTER, points)) < 2.5
    assert abs(result["section_diameter_m"] / scale - 2.0 * TUBE_RADIUS) < 2.0
    assert result["confidence"]["occluded_share"] > 0.02
    assert numpy.allclose(form[:, 1], 0.0)


SLAT = [[60.0 + 380.0 * s, 300.0 - 60.0 * math.sin(math.pi * s)] for s in numpy.linspace(0.0, 1.0, 30)] + [[440.0, 420.0], [60.0, 420.0]]


def polygon_area(points):
    x, y = numpy.asarray(points).T
    return 0.5 * abs(float(numpy.dot(x, numpy.roll(y, -1)) - numpy.dot(y, numpy.roll(x, -1))))


def test_a_sawn_outline_is_traced_with_its_curve_and_scaled_by_its_width(bridge):
    pixels = canvas(500, 480)
    paint(pixels, polygon_cover(pixels, SLAT), WOOD)
    image = saved(bridge.workspace, "slat", pixels)
    result = bridge.ok("measure_part", image=image, kind="sawn", crop=[30, 200, 470, 450], known={"dimension": "length", "metres": 0.38, "source": "synthetic slat"})
    scale = 0.38 / 380.0
    outline = numpy.array(result["wood_saw"]["outline"])
    assert abs(polygon_area(outline) / scale ** 2 - polygon_area(SLAT)) / polygon_area(SLAT) < 0.02
    assert abs(result["size_m"][1] / scale - 180.0) < 2.0
    assert 6 <= result["points"] <= 400
    assert result["verdict"] == "clean"


FOOT = (200.0, 860.0)
TOP = (236.0, 60.0)
KNOWN = {"dimension": "length", "metres": 0.5, "source": "synthetic leg"}


def leg(pixels, start=FOOT, end=TOP, profile=bead_and_cove):
    paint(pixels, turned_cover(pixels, start, end, profile), WOOD)
    return pixels


def ellipse(pixels, centre, radii):
    ys, xs = numpy.mgrid[0:pixels.shape[0], 0:pixels.shape[1]]
    return (((xs - centre[0]) / radii[0]) ** 2 + ((ys - centre[1]) / radii[1]) ** 2 <= 1.0).astype(float)


def test_a_shadowed_foot_and_a_seat_over_the_top_are_held_not_measured(bridge):
    pixels = leg(canvas(420, 920))
    paint(pixels, ellipse(pixels, (200, 862), (60, 10)), (0.2, 0.15, 0.1))
    paint(pixels, polygon_cover(pixels, [[60, 40], [400, 40], [400, 90], [60, 90]]), (0.38, 0.24, 0.12))
    image = saved(bridge.workspace, "seated_leg", pixels)
    result = bridge.ok("measure_part", image=image, kind="turned", crop=[40, 20, 410, 900], axis=[[204, 860], [236, 60]], known=KNOWN)
    assert result["ends"]["start"]["kind"] == "covered" and result["ends"]["start"]["held_share"] > 0.0
    assert result["ends"]["end"]["kind"] == "covered" and result["ends"]["end"]["held_share"] > 0.02
    scale = 0.5 / float(numpy.hypot(36.0, 800.0))
    shares = numpy.array([t for t, _ in result["diameters_m"]])
    measured = numpy.array([d for _, d in result["diameters_m"]]) / 2.0 / scale
    assert numpy.max(numpy.abs(measured - bead_and_cove(shares))) < 3.0


def pommel(share):
    return numpy.where(share > 0.8, 30.0, bead_and_cove(share))


def test_a_square_pommel_span_comes_back_as_squares_with_a_station_at_its_shoulder(bridge):
    image = saved(bridge.workspace, "pommel_leg", leg(canvas(420, 920), profile=pommel))
    result = bridge.ok("measure_part", image=image, kind="turned", crop=[120, 30, 330, 890], axis=[[204, 854], [233, 66]], known=KNOWN,
                       spans=[{"from": 0.8, "to": 1.0, "kind": "square"}], ends=["clean", "clean"])
    assert result["wood_turn"]["squares"] == [[0.8, 1.0]]
    shoulders = [t for t, _ in result["wood_turn"]["stations"] if abs(t - 0.8) < 0.01]
    assert len(shoulders) >= 2
    block = {share for t, share in result["wood_turn"]["stations"] if 0.81 < t <= 1.0}
    assert len(block) == 1


def test_two_photographs_average_and_report_their_spread(bridge):
    first = saved(bridge.workspace, "leg_near", leg(canvas(420, 920)))
    second = saved(bridge.workspace, "leg_far", leg(canvas(420, 920), start=(150.0, 780.0), end=(178.8, 140.0), profile=lambda share: 0.8 * bead_and_cove(share)))
    result = bridge.ok("measure_part", image=first, kind="turned", crop=[120, 30, 330, 890], axis=[[204, 854], [233, 66]], known=KNOWN,
                       views=[{"image": second, "crop": [80, 110, 260, 800], "axis": [[153, 775], [176, 145]]}], ends=["clean", "clean"])
    assert result["spread"]["views"] == 2
    assert result["spread"]["radius_spread_median"] < 0.05
    assert len(result["overlays"]) == 1


def test_an_occluder_only_widens_so_the_narrower_side_is_kept_where_the_sides_disagree(bridge):
    radius, one_sided, _ = narrower_side(numpy.array([10.0, 10.0, 18.0]), numpy.array([10.0, 11.0, 10.0]))
    assert list(radius) == [10.0, 10.5, 10.0] and list(one_sided) == [False, False, True]


def run_all():
    run(globals())


if __name__ == "__main__":
    run_all()
