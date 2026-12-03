import math

from mathutils import Vector

from .lights import aim, exposure_note
from ....core.errors import bad_args
from ....core.limits import HALF_TURN, LEAST_SPOT_ANGLE, MAX_LIGHT_POWER
from ....core.registry import command
from ....core.schema import EXISTS, color, length, number, ref, string, vector3
from ....core.util import degrees, get_object, vec

SHAPE_FIELDS = {"size": ("AREA", "POINT", "SPOT"), "length": ("AREA",), "spot_angle": ("SPOT",), "angle": ("SUN",)}


def shaped(light, args):
    for field, kinds in SHAPE_FIELDS.items():
        if field in args and light.type not in kinds:
            raise bad_args(f"{field} does not apply to a {light.type.lower()} light")
    if "size" in args:
        if light.type == "AREA":
            light.size = args["size"]
        else:
            light.shadow_soft_size = args["size"]
    if "length" in args:
        light.shape = "RECTANGLE"
        light.size_y = args["length"]
    if "spot_angle" in args:
        light.spot_size = math.radians(args["spot_angle"])
    if "angle" in args:
        light.angle = math.radians(args["angle"])


def light_report(obj):
    light = obj.data
    report = {"name": obj.name, "type": light.type.lower(), "energy": round(light.energy, 6), "color": [round(value, 6) for value in light.color],
              "location": vec(obj.matrix_world.translation), "rotation": degrees(obj.rotation_euler)}
    if light.type == "AREA":
        report["size"] = round(light.size, 6)
        if light.shape in ("RECTANGLE", "ELLIPSE"):
            report["length"] = round(light.size_y, 6)
    elif light.type == "SUN":
        report["angle"] = round(math.degrees(light.angle), 6)
    else:
        report["size"] = round(light.shadow_soft_size, 6)
    if light.type == "SPOT":
        report["spot_angle"] = round(math.degrees(light.spot_size), 4)
    return report


@command(
    "light_setup",
    "Change an existing light: its energy, colour, soft-shadow size, strip length, spot cone or sun angle, and aim it at a point.",
    {
        "name": ref(string("Light object to change."), "object", EXISTS),
        "energy": number("Power in watts, or strength for a sun.", 0.0, MAX_LIGHT_POWER),
        "color": color("Light colour, RGB from 0 to 1.", allow_alpha=False),
        "size": length("Soft-shadow size in metres (area: edge length; spot and point: radius)."),
        "length": length("area: the light's length along its local Y in metres, making a rectangular strip light."),
        "spot_angle": number("Spot cone angle in degrees.", LEAST_SPOT_ANGLE, HALF_TURN),
        "angle": number("sun: angular diameter in degrees, which sets how soft its shadows are.", 0.0, HALF_TURN),
        "location": vector3("New location in metres."),
        "target": vector3("Aim the light's -Z axis at this point in metres."),
    },
    ["name"],
    family="lighting",
    intents=("change a light's power or energy", "make a lamp brighter or dimmer", "aim a light at a point", "soften a light's shadows"),
    nearest=(("add_light", "to add a new light"), ("camera_setup", "to change the exposure instead")),
)
def light_setup(ctx, args):
    obj = get_object(args["name"])
    if obj.type != "LIGHT":
        raise bad_args(f"{obj.name} is not a light")
    light = obj.data
    shaped(light, args)
    if "energy" in args:
        light.energy = args["energy"]
    if "color" in args:
        light.color = args["color"]
    if "location" in args:
        obj.location = args["location"]
    if "target" in args:
        aim(ctx, obj, Vector(args["target"]))
    return dict(light_report(obj), exposure=exposure_note(ctx.scene))
