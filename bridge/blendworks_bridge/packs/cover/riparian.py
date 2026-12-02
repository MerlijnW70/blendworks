"""Riparian ground: the plant communities, sediment and drift of a waterside, as ground-cover populations.

Waterside plants zone by how long and how deep the ground lies under water, that is by its height above the water level
(Naiman, Decamps and McClain 2005, "Riparia"; Wetzel 2001, "Limnology", the littoral zone). From the water outwards:
- emergent reeds and rushes (Phragmites australis, Typha, Schoenoplectus) stand in clonal stands with open water between
  them (STANDS, about half the band), in water to about 0.8 m deep and up to
  the water line in lakes and ponds, 40 to 200 shoots per square metre (Haslam 1972); in streams only in the margins and
  shallows: no deeper than 0.5 m and where the local flow over the bed is slack, thinning out from 0.3 to 0.5 m/s, as
  stream macrophytes do (Riis and Biggs 2003, "Hydrologic and hydraulic control of macrophyte establishment and
  performance in streams"), so the thalweg stays open water and the reeds fringe the slack margins and inner bends;
- sedges and rushes (Carex acuta, Juncus effusus, Ellenberg moisture F 9) at the water's edge, from 0.1 m under the water
  line to 0.4 m above it, in tussocks of 20 to 40 leaves with low ground between (TUSSOCKS);
- tall wet grasses and herbs (Phalaris arundinacea, Filipendula ulmaria, Lythrum salicaria, F 8) from 0.2 to 1.0 m above;
- then the meadow (F 5), from about 0.7 m up;
- sedges and wet grasses hold steep banks up to 60 degrees with their roots; only the failure scars of an eroding bank
  stay bare (ground_form);
- mosses on damp, shaded ground near the water: the meadow's own moss, which follows the moisture and shade that the
  water raises there.
In still water the emergent plants form a belt along the margin, not a fill: the belt of small lakes and ponds is 2 to 20 m
wide (Wetzel 2001; Ostendorp 1989, reed belts of central European lakes), the open water beyond it stays open even where
it is shallow enough for reeds, and the belt itself is clonal stands with open leads and channels between them (STANDS,
about half of it open). How wide it is follows the waterside's succession (Hutchinson 1975, hydrosere): from a narrow
fringe on young or managed water (succession 0, BELT_RANGE[0] metres) to a belt that fills every reach shallow enough
(succession 1, the full fill); the default is the geometric centre of the typical width, at DEFAULT_SUCCESSION. A small
pond has no room for a 6 m belt: at the typical stage emergent plants cover a quarter to three quarters of a pond (Biggs et
al. 2005, "15 years of pond assessment in Britain"), so the belt also ends where it has reached a share of the way to the
water's middle, the share that leaves half a round pond open (EMERGENT_COVER) at the default and runs from a fringe at
succession 0 to the whole water at 1.

Each band is a pair of density responses on the meadow field water_height, rising over SOFT metres at its low end and
falling over SOFT at its high end, so the bands overlap as real zones do.

The drift line: litter the high water leaves along its mark (dead leaves, twigs, reed fragments), in a band from 0.25 to
0.6 m above the summer water level of small lowland rivers and lakes and within 6 m of the water; 50 to 200 fragments per
square metre (wrack lines of lowland rivers, Gurnell et al. 2008). Gravel lies where the sediment is gravel (grain from
2 mm) on the lower bank and the bed."""
import math

from .cover_sward import clumps_per_m2
from .meadow_fields import CURRENT_SPAN, STREAM_DEPTH_SPAN, WATER_HEIGHT_SPAN, WATER_REACH_SPAN
from ..terrain.grain_scale import SEDIMENT_CLASSES, grain_field

SOFT = 0.1
WET_GRASS_BLADES = 22
BELT_RANGE = (1.0, 60.0)
TYPICAL_BELT = (2.0, 20.0)
BELT_EDGE = 1.0
REACH_EDGE = 0.05
BELT_POPULATIONS = ("reeds",)
EMERGENT_COVER = 0.5
DEFAULT_REACH = 1.0 - math.sqrt(1.0 - EMERGENT_COVER)
DEFAULT_SUCCESSION = round(math.log(math.sqrt(TYPICAL_BELT[0] * TYPICAL_BELT[1]) / BELT_RANGE[0]) / math.log(BELT_RANGE[1] / BELT_RANGE[0]), 4)
BANK_SLOPE = 60.0
STANDS = {"scale": 7.0, "octaves": 3, "hurst": 0.6, "threshold": 0.5, "softness": 0.25, "seed": 41}
TUSSOCKS = {"scale": 2.5, "octaves": 2, "hurst": 0.6, "threshold": 0.4, "softness": 0.3, "seed": 43}
EMERGENT = (-0.8, 0.05)
EDGE = (-0.1, 0.4)
WET_HERBS = (0.2, 1.0)
MEADOW_FROM = 0.7
DRIFT_BAND = (0.25, 0.6)
DRIFT_REACH = 6.0
GRAVEL_TOP = 0.3
SLACK_SPEED = 0.3
FAST_SPEED = 0.5
STREAM_DEPTH = 0.5
GRAVEL_GRAIN = SEDIMENT_CLASSES["gravel"][0]


def height(metres):
    low, high = WATER_HEIGHT_SPAN
    return min(max((metres - low) / (high - low), 0.0), 1.0)


def reach(metres):
    return min(max(metres / WATER_REACH_SPAN, 0.0), 1.0)


def respond(field, between, values, affects="density"):
    return {"field": field, "affects": affects, "range": [float(value) for value in between], "values": list(values)}


def band(low, high):
    """Density responses for a band of heights above the water level: full between low and high, off SOFT beyond them."""
    return [respond("water_height", (height(low - SOFT), height(low)), (0.0, 1.0)),
            respond("water_height", (height(high), height(high + SOFT)), (1.0, 0.0))]


def above(metres):
    """A density response for ground from this height above the water up: off SOFT below it."""
    return respond("water_height", (height(metres - SOFT), height(metres)), (0.0, 1.0))


NEAR_DRIFT = respond("water_reach", (reach(DRIFT_REACH - 1.0), reach(DRIFT_REACH)), (1.0, 0.0))
SLACK = respond("current", (SLACK_SPEED / CURRENT_SPAN, FAST_SPEED / CURRENT_SPAN), (1.0, 0.0))
SHALLOW_STREAM = respond("stream_depth", ((STREAM_DEPTH - SOFT) / STREAM_DEPTH_SPAN, STREAM_DEPTH / STREAM_DEPTH_SPAN), (1.0, 0.0))
GRAVEL = respond("grain", (grain_field(GRAVEL_GRAIN * 0.5), grain_field(GRAVEL_GRAIN)), (0.0, 1.0))
REED = [0.06, 0.13, 0.05]
REED_DRY = [0.33, 0.27, 0.15]

RIPARIAN = [
    {"name": "reeds", "element": "reed", "phenology": "reed", "form": "geometry", "density": 8.0, "liquid": "ignore", "clumping": {"radius": 1.2, "per_clump": 18.0}, "noise": STANDS,
     "params": {"blades": 5, "leaves": 7, "height": [1.0, 2.2], "width": 0.018, "lean": 8.0, "curvature": 0.55, "color": REED, "dry_color": REED_DRY},
     "slope": [0.0, 30.0], "responses": band(*EMERGENT) + [SLACK, SHALLOW_STREAM]},
    {"name": "edge_sedges", "element": "sedge", "density": 12.0, "liquid": "ignore", "clumping": {"radius": 0.35, "per_clump": 4.0}, "noise": TUSSOCKS,
     "params": {"blades": 28, "height": [0.3, 0.6], "lean": 35.0, "curvature": 0.5},
     "slope": [0.0, BANK_SLOPE], "responses": band(*EDGE)},
    {"name": "wet_grasses", "element": "grass", "phenology": "wet_grass", "density": clumps_per_m2(1.0, WET_GRASS_BLADES), "params": {"blades": WET_GRASS_BLADES, "height": [0.25, 0.6], "lean": 26.0, "curvature": 0.6},
     "slope": [0.0, BANK_SLOPE], "responses": band(*WET_HERBS)},
    {"name": "meadowsweet", "element": "flower", "density": 3.0, "clumping": {"radius": 0.6, "per_clump": 8.0},
     "params": {"height": [0.6, 1.1], "petals": 5, "petal_length": 0.004, "petal_width": 0.003, "centre_radius": 0.003, "petal_color": [0.82, 0.8, 0.66], "centre_color": [0.75, 0.7, 0.45], "leaves": 4, "leaf_width": 0.02},
     "slope": [0.0, 40.0], "responses": band(*WET_HERBS)},
    {"name": "drift_leaves", "element": "leaf", "phenology": "none", "density": 120.0, "params": {"color": [0.2, 0.11, 0.04]}, "responses": band(*DRIFT_BAND) + [NEAR_DRIFT]},
    {"name": "drift_twigs", "element": "twig", "density": 15.0, "responses": band(*DRIFT_BAND) + [NEAR_DRIFT]},
    {"name": "drift_reed", "element": "grass", "phenology": "dead", "density": 40.0, "params": {"blades": 6, "height": [0.1, 0.3], "lean": 85.0, "curvature": 0.2, "width": 0.006, "dry_length": [0.9, 1.0], "color": REED_DRY, "dry_color": REED_DRY},
     "responses": band(*DRIFT_BAND) + [NEAR_DRIFT]},
    {"name": "gravel", "element": "pebble", "density": 80.0, "liquid": "ignore", "params": {"size": [0.006, 0.03], "flatness": 0.45, "roughness": 0.4, "color": [0.3, 0.28, 0.24]},
     "responses": [GRAVEL, respond("water_height", (height(GRAVEL_TOP), height(GRAVEL_TOP + SOFT)), (1.0, 0.0))]},
]
MEADOW_ABOVE = above(MEADOW_FROM)


def belt_width(succession):
    """Width in metres of the emergent belt out from the water line at a succession stage, 0 to 1."""
    return BELT_RANGE[0] * (BELT_RANGE[1] / BELT_RANGE[0]) ** succession


def belt_reach(succession):
    """The share of the way from the water line to the middle of the water the belt reaches: DEFAULT_REACH at the
    default stage, the whole way at 1, a fringe at 0."""
    return DEFAULT_REACH ** ((1.0 - succession) / (1.0 - DEFAULT_SUCCESSION))


def belt_responses(succession):
    """The density responses that end the belt BELT_EDGE metres beyond its width and a little beyond its reach towards the
    middle; none past the field's span or the whole way out, as in an overgrown water that fills every shallow reach."""
    found = []
    width = belt_width(succession)
    if width + BELT_EDGE < WATER_REACH_SPAN:
        found.append(respond("offshore", (width / WATER_REACH_SPAN, (width + BELT_EDGE) / WATER_REACH_SPAN), (1.0, 0.0)))
    share = belt_reach(succession)
    if share + REACH_EDGE < 1.0:
        found.append(respond("offshore_share", (share, share + REACH_EDGE), (1.0, 0.0)))
    return found
