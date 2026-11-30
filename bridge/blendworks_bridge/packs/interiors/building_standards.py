"""Building dimensions from published standards: each default with the range its source allows and the source itself."""

from collections import namedtuple

Standard = namedtuple("Standard", "default low high unit source")

APPROVED_K = "Approved Document K (England, 2013), section 1, table 1.1 and 1.36"
BOUWBESLUIT = "Bouwbesluit 2012 (Netherlands), article 4.27: a habitable room at least 2.6 m high"
NEUFERT = "Neufert, Architects' Data, 4th ed. (2012): dwellings, windows and storey heights"
DIN_18101 = "DIN 18101:2014-08 Doors for residential buildings: nominal sizes, leaf sizes and handle height"
DIN_68121 = "DIN 68121-1 Timber window profiles: IV68 frame and sash sections, 68 mm deep"
EN_1279 = "EN 1279-1 Insulating glass units; the common build-up is 4 mm glass, 16 mm cavity, 4 mm glass"
DIN_18065 = "DIN 18065:2020 Stairs in buildings: step rule 2R + G from 590 to 650 mm, 630 mm the comfortable mean (Blondel)"
BS_5385 = "BS 5385-3:2014 Tiled flooring: joints at least 3 mm wide for floor tiles; BS 5385-1 at least 2 mm on walls"
NWFA = "NWFA Installation Guidelines (2019): end joints of adjacent rows at least 6 in (152 mm) apart, no H-joints"
EN_13489 = "EN 13489 Multi-layer parquet: planks 1.2 to 2.4 m long and 0.12 to 0.24 m wide"
EN_13226 = "EN 13226 Solid parquet elements: herringbone blocks 50 to 90 mm wide, 250 to 600 mm long"
EN_233 = "EN 233 Wallcoverings in roll form: 0.53 m wide rolls with pattern repeats of 0.27 to 0.64 m"
EN_17037 = "EN 17037:2018 Daylight in buildings: illuminance on a reference plane 0.85 m above the floor"
BRE_IRC = "BRE Digest 309/310 (Longmore, Tregenza): split-flux internally reflected component"
EN_410 = "EN 410 Glass in building: light transmittance of clear double glazing about 0.8"

STANDARDS = {
    "ceiling_height": Standard(2.6, 2.4, 3.2, "m", BOUWBESLUIT + "; " + NEUFERT + ": 2.4 to 3.2 m in dwellings"),
    "exterior_wall": Standard(0.3, 0.2, 0.5, "m", NEUFERT + ": cavity and solid outer walls 0.2 to 0.5 m"),
    "partition_wall": Standard(0.1, 0.07, 0.15, "m", NEUFERT + ": stud and block partitions 70 to 150 mm"),
    "door_width": Standard(0.885, 0.635, 1.135, "m", DIN_18101 + ": structural openings 635 to 1135 mm, 885 mm for living rooms"),
    "door_height": Standard(2.01, 1.885, 2.135, "m", DIN_18101 + ": structural openings 1885 to 2135 mm high"),
    "door_leaf_thickness": Standard(0.04, 0.035, 0.06, "m", DIN_18101 + ": interior leaves about 40 mm thick"),
    "door_handle_height": Standard(1.05, 0.85, 1.05, "m", DIN_18101 + ": handle 1050 mm above the finished floor"),
    "window_sill": Standard(0.9, 0.8, 1.1, "m", APPROVED_K + ": guarding needed below 800 mm; " + NEUFERT + ": sills 0.85 to 1.1 m"),
    "window_width": Standard(1.2, 0.5, 2.4, "m", NEUFERT + ": window widths 0.5 to 2.4 m"),
    "window_height": Standard(1.35, 0.6, 1.8, "m", NEUFERT + ": head at door head height, about 2.1 to 2.25 m"),
    "frame_section": Standard(0.068, 0.056, 0.092, "m", DIN_68121 + ": IV56 to IV92 profiles"),
    "glass_pane": Standard(0.004, 0.003, 0.006, "m", EN_1279),
    "glass_cavity": Standard(0.016, 0.006, 0.02, "m", EN_1279),
    "glazing_transmittance": Standard(0.8, 0.75, 0.85, "", EN_410),
    "stair_rise": Standard(0.18, 0.15, 0.22, "m", APPROVED_K + ": private stair rise 150 to 220 mm"),
    "stair_going": Standard(0.27, 0.22, 0.3, "m", APPROVED_K + ": private stair going 220 to 300 mm"),
    "stair_step_rule": Standard(0.63, 0.55, 0.7, "m", APPROVED_K + ": 2R + G from 550 to 700 mm; " + DIN_18065),
    "stair_pitch": Standard(37.0, 25.0, 42.0, "deg", APPROVED_K + ": private stair pitch at most 42 degrees"),
    "stair_width": Standard(0.9, 0.8, 1.2, "m", NEUFERT + ": domestic flights 0.8 to 1.2 m wide"),
    "handrail_height": Standard(0.9, 0.9, 1.0, "m", APPROVED_K + ": handrail 900 to 1000 mm above the pitch line"),
    "nosing": Standard(0.02, 0.015, 0.03, "m", APPROVED_K + ": open risers overlap at least 16 mm; nosings 15 to 30 mm"),
    "skirting_height": Standard(0.12, 0.07, 0.2, "m", NEUFERT + ": skirting boards 70 to 200 mm"),
    "plank_width": Standard(0.18, 0.12, 0.24, "m", EN_13489),
    "plank_length": Standard(1.8, 1.2, 2.4, "m", EN_13489),
    "plank_stagger": Standard(0.3, 0.152, 0.6, "m", NWFA),
    "herringbone_width": Standard(0.07, 0.05, 0.09, "m", EN_13226),
    "herringbone_length": Standard(0.42, 0.25, 0.6, "m", EN_13226),
    "floor_tile": Standard(0.3, 0.1, 1.2, "m", BS_5385 + "; square floor tiles 100 to 1200 mm"),
    "floor_grout": Standard(0.003, 0.003, 0.01, "m", BS_5385),
    "wall_grout": Standard(0.002, 0.002, 0.006, "m", BS_5385),
    "wallpaper_width": Standard(0.53, 0.52, 0.7, "m", EN_233),
    "wallpaper_repeat": Standard(0.53, 0.27, 0.64, "m", EN_233),
    "reference_plane": Standard(0.85, 0.75, 0.85, "m", EN_17037),
}


def value(key):
    return STANDARDS[key].default


def within(key, amount, slack=1e-9):
    entry = STANDARDS[key]
    return entry.low - slack <= amount <= entry.high + slack


def describe(keys=None):
    chosen = STANDARDS if keys is None else {key: STANDARDS[key] for key in keys}
    return {key: {"default": entry.default, "range": [entry.low, entry.high], "unit": entry.unit, "source": entry.source}
            for key, entry in chosen.items()}
