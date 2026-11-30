import math

from ..modelling.chain import ChainSizes
from .crank_layout import block_length
from .engine_design import DesignError
from .engine_sources import CHAIN_PITCHES
from .valve_layout import bank_sides

MIN_CRANK_TEETH = 18
HUB_MARGIN = 0.006
CAM_GAP = 0.004
GAP = 0.004
COVER_WALL = 0.0035
COVER_CLEARANCE = 0.013
RIB_PITCH = 0.00356
RIBS = 6
BELT_GAP = 0.006
PULLEY_FLANGE = 0.005


def teeth_for(design, pitch):
    snout = design.main_journal / 2.0 * 0.72
    return max(MIN_CRANK_TEETH, math.ceil(math.pi / math.asin(pitch / (2.0 * (snout + HUB_MARGIN)))))


def cam_spacing(design):
    sides = bank_sides(design, 0)
    (u1, w1), (u2, w2) = (side.cam_axis(design) for side in sides.values())
    return math.hypot(u1 - u2, w1 - w2)


def chain_pitch(design):
    spacing = cam_spacing(design)
    for pitch in sorted(CHAIN_PITCHES.values(), reverse=True):
        teeth = 2 * teeth_for(design, pitch)
        tip = pitch * (0.6 + 1.0 / math.tan(math.pi / teeth)) / 2.0
        if 2.0 * tip + CAM_GAP <= spacing:
            return pitch
    raise DesignError("the cam sprockets do not fit side by side at any ISO 606 pitch; the cams sit too close")


def crank_teeth(design):
    return teeth_for(design, chain_pitch(design))


def pitch_radius(pitch, teeth):
    return pitch / (2.0 * math.sin(math.pi / teeth))


def sizes(design):
    return ChainSizes(chain_pitch(design), {})


def plane_x(design, bank):
    width = sizes(design).pin_half_length() * 2.0
    return block_length(design)[0] - GAP - width / 2.0 - bank * (width + GAP)


def chain_front(design):
    width = sizes(design).pin_half_length() * 2.0
    return plane_x(design, design.banks - 1) - width / 2.0


def cover_front(design):
    return chain_front(design) - GAP - COVER_WALL


def belt_width():
    return RIBS * RIB_PITCH


def belt_x(design):
    return cover_front(design) - BELT_GAP - belt_width() / 2.0


def snout_end(design):
    return belt_x(design) - belt_width() / 2.0 - PULLEY_FLANGE
