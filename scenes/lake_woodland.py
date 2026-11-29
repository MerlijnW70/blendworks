"""The woodland of the lake example, laid out by rules from the scene: a forest on the far bank whose edge faces the lake
across the river mouth, copses scattered over the dry land around the lake, a hedgerow along a field edge that runs away
from the viewer, and with the horizon option the patches of the distant forest carried on into the land. The middle of
the forest's rim is the subject of a camera in front of the edge. The canopy the woodland writes (meadow_canopy) feeds the meadow fields'
shade, which thins the grass and flowers of the meadow preset and grows moss under the trees."""
import os

import numpy

VARIANTS = int(os.environ.get("BLENDWORKS_TREE_VARIANTS", "2"))
DETAIL = float(os.environ.get("BLENDWORKS_TREE_DETAIL", "1.0"))
PARALLEL = os.environ.get("BLENDWORKS_TREE_PARALLEL", "1") != "0"
WORKERS = int(os.environ.get("BLENDWORKS_TREE_WORKERS", "0"))
FOREST_RIM = 30.0
FOREST_DEPTH = 300.0
FOREST_HALF = 130.0
FOREST_SLANT = 70.0
RIM_WANDER = 8.0
RIM_WAVELENGTH = 60.0
COPSE_AREA = 140.0
COPSES = 5
COPSE_RADIUS = 11.0
HEDGE_SIDE = 60.0
HEDGE_LENGTH = 240.0


def frame(eye, mouth):
    ahead = numpy.asarray(mouth[:2], dtype=float) - numpy.asarray(eye[:2], dtype=float)
    ahead /= numpy.linalg.norm(ahead)
    return ahead, numpy.array([-ahead[1], ahead[0]])


def forest_outline(eye, mouth):
    """The far-bank forest: its rim faces the lake across the river mouth, slanted so the edge is seen in depth."""
    ahead, side = frame(eye, mouth)
    rim = numpy.asarray(mouth[:2], dtype=float) + ahead * FOREST_RIM
    far = rim + ahead * FOREST_DEPTH
    near_corner, far_corner = rim - side * FOREST_HALF, rim + side * FOREST_HALF + ahead * FOREST_SLANT
    return [near_corner, far_corner, far + side * FOREST_HALF, far - side * FOREST_HALF]


def stands(eye, mouth, centre, field):
    ahead, side = frame(eye, mouth)
    outline = forest_outline(eye, mouth)
    start = numpy.asarray(eye[:2], dtype=float) + side * HEDGE_SIDE
    line = [start, start + ahead * 0.5 * HEDGE_LENGTH + side * 8.0, start + ahead * HEDGE_LENGTH + side * 22.0]
    found = [
        {"kind": "forest", "outline": [[float(x), float(y)] for x, y in outline]},
        {"kind": "copses", "centre": [float(centre[0]), float(centre[1])], "radius": COPSE_AREA, "count": COPSES, "copse_radius": COPSE_RADIUS},
        {"kind": "hedgerow", "line": [[float(x), float(y)] for x, y in line]},
    ]
    if field:
        found.append({"kind": "forest", "field": field})
    return found


def grow(cmd, tiles, eye, mouth, centre, field=None, seed=7):
    return cmd("woodland", name="Woodland", ground=list(tiles), stands=stands(eye, mouth, centre, field), variants=VARIANTS,
               points_share=min(1.0, DETAIL), detail="full" if DETAIL >= 1.0 else "low", rim_wander=RIM_WANDER, rim_wavelength=RIM_WAVELENGTH,
               parallel=PARALLEL, seed=seed, **({"workers": WORKERS} if WORKERS else {}))


def rim_middle(eye, mouth):
    """The middle of the forest's rim, the side that faces the lake."""
    outline = forest_outline(eye, mouth)
    return 0.5 * (numpy.asarray(outline[0]) + numpy.asarray(outline[1]))


def summary(result):
    keep = ("plants", "classes", "class_shares", "regularity", "clustering", "species", "budget")
    report = {key: result[key] for key in keep}
    report["layers"] = {key: value["count"] for key, value in result["layers"].items()}
    report["stands"] = [{key: stand[key] for key in ("kind", "area", "counts")} for stand in result["stands"]]
    report["canopy"] = {name: entry["covered_share"] for name, entry in result["canopy"]["ground"].items() if entry["covered_share"] > 0.0}
    return report

