from dataclasses import dataclass

SOURCES = {
    "heywood_2018": "J. B. Heywood, Internal Combustion Engine Fundamentals, 2nd ed., McGraw-Hill 2018: ch. 2 (geometry, crank-slider), ch. 6 (valve sizes, lift, timing)",
    "hoag_2016": "K. Hoag, B. Dondlinger, Vehicular Engine Design, 2nd ed., Springer 2016: ch. 9-12 (block, head, crankshaft, bearings, valvetrain)",
    "mahle_2016": "MAHLE GmbH, Pistons and Engine Testing, 2nd ed., Springer Vieweg 2016: ch. 2 (piston main dimensions)",
    "iso_4014": "ISO 4014:2011 hexagon head bolts, product grades A and B",
    "iso_7089": "ISO 7089:2000 plain washers, normal series",
    "iso_606": "ISO 606:2015 short-pitch transmission precision roller chains",
    "sae_j824": "SAE J824 engine rotation and cylinder numbering",
    "sae_j1459": "SAE J1459 V-ribbed belts and pulleys",
    "nadca_2015": "NADCA Product Specification Standards for Die Castings, 2015: draft and fillet radii of aluminium castings",
}


@dataclass(frozen=True)
class Rule:
    low: float
    value: float
    high: float
    source: str
    measure: str


RULES = {
    "unit_displacement": Rule(0.0003, 0.0004, 0.0007, "heywood_2018", "swept volume per cylinder of passenger-car engines, cubic metres"),
    "bore_stroke_ratio": Rule(0.8, 1.0, 1.2, "heywood_2018", "bore over stroke of passenger-car spark-ignition engines"),
    "rod_crank_ratio": Rule(3.0, 3.3, 4.0, "heywood_2018", "connecting rod length over crank radius"),
    "compression_ratio": Rule(8.0, 10.5, 12.5, "heywood_2018", "spark-ignition compression ratio"),
    "bore_spacing_ratio": Rule(1.1, 1.18, 1.3, "hoag_2016", "cylinder centre distance over bore, siamesed aluminium block with liners"),
    "deck_thickness_ratio": Rule(0.1, 0.12, 0.16, "hoag_2016", "closed-deck thickness over bore"),
    "liner_wall_ratio": Rule(0.04, 0.055, 0.08, "hoag_2016", "cylinder wall (liner and cast wall) over bore"),
    "water_jacket_ratio": Rule(0.04, 0.06, 0.08, "hoag_2016", "water jacket width around the cylinder walls over bore"),
    "jacket_depth_ratio": Rule(0.5, 0.65, 0.9, "hoag_2016", "water jacket depth below the deck over stroke; covers the top ring travel"),
    "oil_gallery_ratio": Rule(0.1, 0.13, 0.16, "hoag_2016", "main oil gallery diameter over bore"),
    "outer_wall": Rule(0.0035, 0.0045, 0.006, "hoag_2016", "cast aluminium outer wall thickness, metres"),
    "main_journal_ratio": Rule(0.6, 0.68, 0.75, "hoag_2016", "main journal diameter over bore"),
    "pin_journal_ratio": Rule(0.5, 0.57, 0.65, "hoag_2016", "crank pin diameter over bore"),
    "main_width_ratio": Rule(0.2, 0.24, 0.3, "hoag_2016", "main bearing width over bore"),
    "pin_width_ratio": Rule(0.2, 0.24, 0.3, "hoag_2016", "rod big-end width over bore"),
    "web_ratio": Rule(0.15, 0.2, 0.26, "hoag_2016", "crank web thickness over bore"),
    "bearing_clearance_ratio": Rule(0.0005, 0.001, 0.0015, "hoag_2016", "journal bearing diametral clearance over journal diameter"),
    "compression_height_ratio": Rule(0.28, 0.34, 0.45, "mahle_2016", "piston compression height over bore"),
    "piston_length_ratio": Rule(0.55, 0.65, 0.8, "mahle_2016", "piston total length over bore"),
    "wrist_pin_ratio": Rule(0.2, 0.23, 0.26, "mahle_2016", "piston pin diameter over bore"),
    "top_land_ratio": Rule(0.06, 0.08, 0.1, "mahle_2016", "top land height over bore"),
    "ring_height": Rule(0.0008, 0.0012, 0.0015, "mahle_2016", "compression ring axial height, metres"),
    "piston_clearance_ratio": Rule(0.0003, 0.0005, 0.001, "mahle_2016", "piston skirt diametral clearance over bore"),
    "deck_clearance": Rule(0.0, 0.0008, 0.0015, "hoag_2016", "piston crown below the deck at top dead centre, metres"),
    "gasket_thickness": Rule(0.0005, 0.0008, 0.0012, "hoag_2016", "compressed multi-layer steel head gasket, metres"),
    "intake_valve_ratio_2": Rule(0.43, 0.45, 0.46, "heywood_2018", "intake valve head diameter over bore, two valves per cylinder"),
    "exhaust_valve_ratio_2": Rule(0.35, 0.37, 0.4, "heywood_2018", "exhaust valve head diameter over bore, two valves per cylinder"),
    "intake_valve_ratio_4": Rule(0.35, 0.36, 0.37, "heywood_2018", "intake valve head diameter over bore, four valves per cylinder"),
    "exhaust_valve_ratio_4": Rule(0.28, 0.3, 0.32, "heywood_2018", "exhaust valve head diameter over bore, four valves per cylinder"),
    "lift_ratio": Rule(0.2, 0.25, 0.3, "heywood_2018", "maximum valve lift over valve head diameter"),
    "valve_angle": Rule(10.0, 20.0, 25.0, "hoag_2016", "valve stem angle from the cylinder axis in a pent-roof chamber, degrees"),
    "stem_ratio": Rule(0.18, 0.2, 0.25, "hoag_2016", "valve stem diameter over head diameter"),
    "valve_length_ratio": Rule(2.8, 3.3, 4.0, "hoag_2016", "valve overall length over head diameter"),
    "valve_lash": Rule(0.00015, 0.0002, 0.0003, "hoag_2016", "cold valve lash of bucket tappets, metres"),
    "nose_radius": Rule(0.002, 0.003, 0.005, "hoag_2016", "smallest cam nose radius of curvature, metres"),
    "intake_opens": Rule(5.0, 10.0, 20.0, "heywood_2018", "intake opens before top dead centre, crank degrees"),
    "intake_closes": Rule(40.0, 50.0, 60.0, "heywood_2018", "intake closes after bottom dead centre, crank degrees"),
    "exhaust_opens": Rule(40.0, 50.0, 60.0, "heywood_2018", "exhaust opens before bottom dead centre, crank degrees"),
    "exhaust_closes": Rule(5.0, 10.0, 20.0, "heywood_2018", "exhaust closes after top dead centre, crank degrees"),
    "bank_angle": Rule(60.0, 90.0, 90.0, "hoag_2016", "V bank angle, degrees"),
    "head_bolt_ratio": Rule(0.12, 0.13, 0.15, "hoag_2016", "head bolt nominal diameter over bore"),
    "cover_bolt_spacing": Rule(0.06, 0.08, 0.1, "hoag_2016", "flange bolt spacing of covers and pans, metres"),
    "draft_angle": Rule(1.0, 2.0, 3.0, "nadca_2015", "draft of cast outer walls, degrees"),
    "rib_thickness_ratio": Rule(0.6, 1.0, 1.25, "nadca_2015", "rib thickness at its root over the adjoining wall thickness"),
    "rib_depth_ratio": Rule(2.0, 3.0, 5.0, "nadca_2015", "rib depth over rib thickness"),
    "fillet_radius": Rule(0.0015, 0.003, 0.006, "nadca_2015", "inside fillet radius of aluminium castings, metres"),
}

CHAIN_PITCHES = {"06B": 0.009525, "05B": 0.008, "04B": 0.006}
CHAIN_SOURCE = "iso_606"

FIRING_ORDERS = {
    ("inline", 2): (1, 2),
    ("inline", 3): (1, 2, 3),
    ("inline", 4): (1, 3, 4, 2),
    ("inline", 5): (1, 2, 4, 5, 3),
    ("inline", 6): (1, 5, 3, 6, 2, 4),
    ("inline", 7): (1, 3, 5, 7, 2, 4, 6),
    ("inline", 8): (1, 6, 2, 5, 8, 3, 7, 4),
    ("v", 6): (1, 2, 3, 4, 5, 6),
    ("v", 8): (1, 8, 4, 3, 6, 5, 7, 2),
}

CYLINDERS = {"inline": (2, 3, 4, 5, 6, 7, 8), "v": (6, 8)}


def rule(name):
    return RULES[name].value
