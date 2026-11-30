import math

FRONT_WALL_SHARE = 0.15
BORE_SEGMENTS = 48
WRIST_SEGMENTS = 32
PIN_FIT = 0.00004
FLANGE_GAP = 0.0008


def throws(design):
    spacing = design.bore_spacing
    count = design.cylinders // design.banks
    centres = [(index - (count - 1) / 2.0) * spacing for index in range(count)]
    return centres


def main_positions(design):
    centres = throws(design)
    half = design.bore_spacing / 2.0
    return [centres[0] - half] + [centre + half for centre in centres]


def block_length(design):
    mains = main_positions(design)
    reach = design.main_width / 2.0 + design.main_width * FRONT_WALL_SHARE + design.bank_offset / 2.0
    return mains[0] - reach, mains[-1] + reach


def main_bore(design):
    return design.main_journal / 2.0 / math.cos(math.pi / BORE_SEGMENTS) + design.bearing_clearance / 2.0


def pin_bore(design):
    return design.pin_journal / 2.0 / math.cos(math.pi / BORE_SEGMENTS) + design.bearing_clearance / 2.0


def wrist_bore(design):
    return design.wrist_pin / 2.0 / math.cos(math.pi / WRIST_SEGMENTS) + PIN_FIT


def flange_start(design):
    return block_length(design)[1] + FLANGE_GAP


def flange_end(design):
    return flange_start(design) + design.web * 0.6
