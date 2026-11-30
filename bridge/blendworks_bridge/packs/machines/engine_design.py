import math
from dataclasses import dataclass, field

from .engine_sources import CYLINDERS, FIRING_ORDERS, RULES


ROD_BOSS_REACH = 1.75
WEB_REACH = 1.3
LINER_CLEARANCE = 0.005
SWING_CLEARANCE = 0.008
SIDE_PLAY = 0.0002


class DesignError(ValueError):
    pass


@dataclass(frozen=True)
class Cylinder:
    number: int
    bank: int
    throw: int
    x: float
    bank_angle: float
    fires_at: float
    pin_angle: float


@dataclass
class Design:
    layout: str
    cylinders: int
    bank_angle: float
    bore: float
    stroke: float
    rod_length: float
    compression_ratio: float
    firing_order: tuple
    valves: int
    derived: dict = field(default_factory=dict)
    rules: dict = field(default_factory=dict)
    layout_of: list = field(default_factory=list)

    def __getattr__(self, name):
        derived = self.__dict__.get("derived", {})
        if name in derived:
            return derived[name]
        raise AttributeError(name)

    @property
    def crank_radius(self):
        return self.stroke / 2.0

    @property
    def banks(self):
        return 2 if self.layout == "v" else 1

    @property
    def displacement(self):
        return self.cylinders * math.pi / 4.0 * self.bore ** 2 * self.stroke

    def bank_angles(self):
        if self.layout == "inline":
            return (0.0,)
        return (-self.bank_angle / 2.0, self.bank_angle / 2.0)

    def bank_cylinders(self, bank):
        return [cylinder for cylinder in self.layout_of if cylinder.bank == bank]

    def report(self):
        return {
            "layout": self.layout, "cylinders": self.cylinders, "bank_angle": self.bank_angle if self.layout == "v" else None,
            "bore": round(self.bore, 6), "stroke": round(self.stroke, 6), "rod_length": round(self.rod_length, 6),
            "compression_ratio": self.compression_ratio, "firing_order": list(self.firing_order), "valves": self.valves,
            "displacement_litres": round(self.displacement * 1000.0, 3),
            "derived": {name: round(value, 6) if isinstance(value, float) else value for name, value in self.derived.items()},
            "rules": self.rules,
        }


def chosen(name, given, used):
    spec = RULES[name]
    value = spec.value if given is None else given
    used[name] = {"value": value, "range": [spec.low, spec.high], "source": spec.source, "measure": spec.measure}
    return value


def bore_and_stroke(cylinders, bore, stroke, displacement, used):
    ratio = chosen("bore_stroke_ratio", None, used)
    if bore is not None and stroke is not None:
        return bore, stroke
    if bore is not None:
        return bore, bore / ratio
    if stroke is not None:
        return stroke * ratio, stroke
    unit = (displacement / cylinders) if displacement is not None else chosen("unit_displacement", None, used)
    bore = (4.0 * unit * ratio / math.pi) ** (1.0 / 3.0)
    return bore, bore / ratio


def check_firing_order(order, cylinders):
    if sorted(order) != list(range(1, cylinders + 1)):
        raise DesignError(f"firing_order must name every cylinder 1 to {cylinders} once")
    if order[0] != 1:
        raise DesignError("firing_order starts with cylinder 1")
    return tuple(order)


def place_cylinders(design):
    n = design.cylinders
    interval = 720.0 / n
    spacing = design.derived["bore_spacing"]
    offset = design.derived["bank_offset"]
    throws = n // design.banks
    cylinders = []
    for number in range(1, n + 1):
        if design.layout == "v":
            bank, throw = (number - 1) % 2, (number - 1) // 2
            shift = -offset / 2.0 if bank == 0 else offset / 2.0
        else:
            bank, throw, shift = 0, number - 1, 0.0
        x = (throw - (throws - 1) / 2.0) * spacing + shift
        angle = design.bank_angles()[bank]
        fires = design.firing_order.index(number) * interval
        pin = (angle + fires) % 360.0
        cylinders.append(Cylinder(number, bank, throw, x, angle, fires, pin))
    return cylinders


def valve_sizes(design, used):
    count = design.valves // 2
    intake = chosen(f"intake_valve_ratio_{design.valves}", None, used) * design.bore
    exhaust = chosen(f"exhaust_valve_ratio_{design.valves}", None, used) * design.bore
    lift = chosen("lift_ratio", None, used)
    for name in ("intake_opens", "intake_closes", "exhaust_opens", "exhaust_closes"):
        chosen(name, None, used)
    return {"valve_lash": chosen("valve_lash", None, used), "valve_length_ratio": chosen("valve_length_ratio", None, used),
            "stem_ratio": chosen("stem_ratio", None, used), "valves_per_side": count, "intake_valve": intake, "exhaust_valve": exhaust, "intake_lift": lift * intake, "exhaust_lift": lift * exhaust}


def crank_sizes(design, used):
    b = design.bore
    main_d = chosen("main_journal_ratio", None, used) * b
    pin_d = chosen("pin_journal_ratio", None, used) * b
    main_w = chosen("main_width_ratio", None, used) * b
    pin_w = chosen("pin_width_ratio", None, used) * b
    web = chosen("web_ratio", None, used) * b
    pins_per_throw = design.banks
    needed = main_w + 2.0 * web + pins_per_throw * pin_w
    spacing = max(chosen("bore_spacing_ratio", None, used) * b, needed)
    web = (spacing - main_w - pins_per_throw * pin_w) / 2.0 - SIDE_PLAY
    if main_d / 2.0 + pin_d / 2.0 <= design.crank_radius:
        overlap = 0.0
    else:
        overlap = main_d / 2.0 + pin_d / 2.0 - design.crank_radius
    return {"main_journal": main_d, "pin_journal": pin_d, "main_width": main_w, "pin_width": pin_w, "web": web,
            "bore_spacing": spacing, "bank_offset": pin_w if design.layout == "v" else 0.0, "journal_overlap": overlap,
            "bearing_clearance": chosen("bearing_clearance_ratio", None, used) * main_d}


def piston_sizes(design, used):
    b = design.bore
    return {"compression_height": chosen("compression_height_ratio", None, used) * b,
            "piston_length": chosen("piston_length_ratio", None, used) * b,
            "wrist_pin": chosen("wrist_pin_ratio", None, used) * b,
            "top_land": chosen("top_land_ratio", None, used) * b,
            "ring_height": chosen("ring_height", None, used),
            "piston_clearance": chosen("piston_clearance_ratio", None, used) * b}


def crank_train_reach(design, d):
    web = design.crank_radius + WEB_REACH * d["pin_journal"] / 2.0
    rod = design.crank_radius + ROD_BOSS_REACH * d["pin_journal"] / 2.0
    return max(web, math.sqrt(max(rod ** 2 - (design.bore / 2.0) ** 2, 0.0)))


def block_sizes(design, used):
    b, d = design.bore, design.derived
    deck_clearance = chosen("deck_clearance", None, used)
    deck_height = design.crank_radius + design.rod_length + d["compression_height"] + deck_clearance
    swing = design.crank_radius + d["pin_journal"] / 2.0 * ROD_BOSS_REACH
    counterweight = design.crank_radius + d["pin_journal"] * 0.25
    skirt_bottom = design.rod_length - design.crank_radius - (d["piston_length"] - d["compression_height"])
    return {"water_jacket": chosen("water_jacket_ratio", None, used) * b, "jacket_depth": chosen("jacket_depth_ratio", None, used) * design.stroke,
            "oil_gallery": chosen("oil_gallery_ratio", None, used) * b, "liner_bottom": max(skirt_bottom - 0.003, crank_train_reach(design, d) + LINER_CLEARANCE),
            "head_bolt": chosen("head_bolt_ratio", None, used) * b, "cover_bolt_spacing": chosen("cover_bolt_spacing", None, used),
            "deck_clearance": deck_clearance, "deck_height": deck_height, "deck_thickness": chosen("deck_thickness_ratio", None, used) * b,
            "liner_wall": chosen("liner_wall_ratio", None, used) * b, "outer_wall": chosen("outer_wall", None, used),
            "gasket": chosen("gasket_thickness", None, used), "swing_radius": max(swing, counterweight) + SWING_CLEARANCE,
            "counterweight_radius": counterweight, "skirt_depth": max(d["main_journal"] / 2.0 + 0.012, counterweight + 0.018),
            "draft": chosen("draft_angle", None, used), "fillet": chosen("fillet_radius", None, used),
            "rib_thickness": chosen("rib_thickness_ratio", None, used) * chosen("outer_wall", None, used),
            "rib_depth": chosen("rib_depth_ratio", None, used) * chosen("rib_thickness_ratio", None, used) * chosen("outer_wall", None, used)}


def chamber_sizes(design, used):
    b, d = design.bore, design.derived
    angle = math.radians(chosen("valve_angle", None, used))
    radius = b / 2.0
    swept = math.pi / 4.0 * b ** 2 * design.stroke
    clearance_volume = swept / (design.compression_ratio - 1.0)
    roof_height = radius * math.tan(angle)
    roof = math.tan(angle) * radius ** 3 * (math.pi - 4.0 / 3.0)
    gap = math.pi * radius ** 2 * (d["deck_clearance"] + d["gasket"])
    crown_radius = 0.8 * radius
    dome = (roof + gap - clearance_volume) / (math.pi * crown_radius ** 2)
    return {"valve_angle": math.degrees(angle), "clearance_volume": clearance_volume, "roof_height": roof_height,
            "roof_volume": roof, "dome_height": dome, "dome_radius": crown_radius}


def build_design(layout="inline", cylinders=4, bank_angle=None, bore=None, stroke=None, rod_length=None, displacement=None,
                 compression_ratio=None, firing_order=None, valves=4):
    if layout not in CYLINDERS or cylinders not in CYLINDERS[layout]:
        raise DesignError(f"a {layout} engine has {', '.join(str(n) for n in CYLINDERS.get(layout, ()))} cylinders")
    if valves not in (2, 4):
        raise DesignError("valves per cylinder is 2 or 4")
    used = {}
    bore, stroke = bore_and_stroke(cylinders, bore, stroke, displacement, used)
    if rod_length is None:
        rod_length = chosen("rod_crank_ratio", None, used) * stroke / 2.0
    ratio = chosen("compression_ratio", compression_ratio, used)
    angle = chosen("bank_angle", bank_angle, used) if layout == "v" else 0.0
    order = check_firing_order(firing_order or FIRING_ORDERS[(layout, cylinders)], cylinders)
    design = Design(layout, cylinders, angle, bore, stroke, rod_length, ratio, order, valves, rules=used)
    if rod_length <= stroke / 2.0 * 2.0:
        raise DesignError("rod_length must exceed twice the crank radius")
    for part in (crank_sizes, piston_sizes, block_sizes, valve_sizes, chamber_sizes):
        design.derived.update(part(design, used))
    design.layout_of = place_cylinders(design)
    return design


