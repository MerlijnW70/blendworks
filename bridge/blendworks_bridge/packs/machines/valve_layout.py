import math
from dataclasses import dataclass

from .cam_profile import make_lobe
from .engine_design import DesignError
from .engine_sources import RULES

SIDES = ("intake", "exhaust")
VALVE_MARGIN_RATIO = 0.025
BRIDGE_RATIO = 0.05
BUCKET_CROWN = 0.003
RETAINER_DROP = 0.007
RETAINER_FLANGE = 0.0015
SPRING_MARGIN = 0.004
PLUG_RADIUS_RATIO = 0.075


@dataclass(frozen=True)
class Side:
    name: str
    sign: float
    diameter: float
    lift: float
    offset_u: float
    offsets_x: tuple
    length: float
    stem: float
    lobe: object
    bucket: float
    bucket_height: float
    spring_height: float
    centre: float

    def seat_height(self, design):
        return roof_height_at(design, self.offset_u)

    def axis(self, design):
        angle = math.radians(design.valve_angle)
        return self.sign * math.sin(angle), math.cos(angle)

    def along(self, design, distance):
        du, dw = self.axis(design)
        return self.sign * self.offset_u + du * distance, self.seat_height(design) + dw * distance

    def cam_distance(self, design):
        return self.length + BUCKET_CROWN + design.valve_lash + self.lobe.base_radius

    def cam_axis(self, design):
        return self.along(design, self.cam_distance(design))

    def retainer(self):
        return self.length - RETAINER_DROP

    def spring_seat(self):
        return self.retainer() - RETAINER_FLANGE - self.spring_height


def roof_height_at(design, u):
    floor = design.deck_height + design.gasket
    return floor + design.roof_height - abs(u) * math.tan(math.radians(design.valve_angle))


def intake_sign(design, bank):
    if design.layout == "inline":
        return 1.0
    return 1.0 if bank == 0 else -1.0


def valve_offsets(design, diameter):
    radius = design.bore / 2.0
    margin = VALVE_MARGIN_RATIO * design.bore
    count = design.valves_per_side
    if count == 1:
        xs = (0.0,)
    else:
        pitch = diameter + BRIDGE_RATIO * diameter
        xs = tuple((index - (count - 1) / 2.0) * pitch for index in range(count))
    reach = radius - diameter / 2.0 - margin
    widest = max(abs(x) for x in xs)
    if reach <= widest:
        raise DesignError("the valves do not fit in the bore; use fewer valves or a larger bore")
    u = math.sqrt(reach ** 2 - widest ** 2)
    if u < diameter / 2.0 + margin:
        raise DesignError("intake and exhaust valves overlap at this bore")
    return u, xs


def make_side(design, name, sign):
    diameter = design.derived[f"{name}_valve"]
    lift = design.derived[f"{name}_lift"]
    u, xs = valve_offsets(design, diameter)
    lash = design.valve_lash
    opens, closes = (design.rules["intake_opens"]["value"], design.rules["intake_closes"]["value"]) if name == "intake" else \
        (design.rules["exhaust_opens"]["value"], design.rules["exhaust_closes"]["value"])
    duration = 180.0 + opens + closes
    centre = 360.0 + (180.0 - opens + closes) / 2.0 if name == "intake" else 180.0 - opens + duration / 2.0
    lobe = make_lobe(lift + lash, duration, RULES["nose_radius"].value)
    bucket = lobe.tappet_diameter()
    bucket_height = 0.75 * bucket
    return Side(name, sign, diameter, lift, u, xs, design.valve_length_ratio * diameter, design.stem_ratio * diameter, lobe, bucket, bucket_height,
                bucket_height + lift + SPRING_MARGIN, centre)


def bank_sides(design, bank):
    sign = intake_sign(design, bank)
    return {"intake": make_side(design, "intake", sign), "exhaust": make_side(design, "exhaust", -sign)}


def plug_point(design):
    if design.valves == 4:
        return 0.0, 0.0
    return design.bore * 0.28, 0.0


def plug_radius(design):
    return PLUG_RADIUS_RATIO * design.bore


def valve_lift(side, cylinder, crank_angle, lash):
    cam = side.lobe.cam_lift((crank_angle - cylinder.fires_at - side.centre) / 2.0)
    return max(0.0, cam - lash)
