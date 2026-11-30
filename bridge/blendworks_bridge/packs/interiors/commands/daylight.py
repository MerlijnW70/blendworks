"""The daylight command: sky portals over a room's windows and the interior exposure from its measured illuminance."""

import math

from .. import building_standards, interior_age, interior_camera, interior_daylight, interior_dust, interior_mesh, interior_trace
from ...render import camera_exposure
from ....core.errors import bad_args
from ..joinery_frame import shell_of
from ....core.limits import FRACTION, MAX_EXPOSURE_STOPS, MAX_SEED
from ..limits_interior import DAYLIGHT_GRID, FEWEST_DAYLIGHT_RAYS, FINEST_DAYLIGHT_GRID, MOST_DAYLIGHT_RAYS, MOST_ROOMS
from ....core.registry import command
from ....core.schema import EXISTS, array, boolean, integer, number, ref, string


ROOM_METERING = "average"


@command(
    "daylight",
    "Daylight in rooms: sky portals over every window and the interior exposure set from the illuminance measured on the reference plane.",
    {
        "walls": ref(string("Walls object made by the room command."), "object", EXISTS),
        "rooms": array(string("Room name."), "Rooms to measure. Default: every room.", 1, MOST_ROOMS),
        "exposure_room": string("Room whose median illuminance sets the scene exposure, as an incident meter held there. Default: the brightest measured room."),
        "exposure": string("meter: render_final meters the rendered room (its average luminance at middle grey, the window and sun patches rolled off by the view); "
                           "set: the exposure an incident meter at the room's measured median illuminance gives; keep: only measure.", ["meter", "set", "keep"], "set"),
        "compensation": number("Stops added to the metered exposure.", -MAX_EXPOSURE_STOPS, MAX_EXPOSURE_STOPS, 0.0),
        "portals": boolean("Place a sky portal over every window.", True),
        "grid": number("Spacing of the measuring points in metres (EN 17037 grid).", FINEST_DAYLIGHT_GRID, DAYLIGHT_GRID, 0.5),
        "dust": number("Airborne dust that glints in the sun shafts, 0 to 1. Default: the room's age's dust.", 0.0, FRACTION),
        "beam": boolean("A faint forward-scattering haze inside the sun shafts, so the beam is just perceptible.", True),
        "seed": integer("Seed of the dust specks.", 0, MAX_SEED, 0),
        "camera": ref(string("Camera to frame as an interior photographer does: levelled so verticals stay vertical, the frame kept by a lens shift."), "object", EXISTS),
        "rays": integer("Hemisphere rays per point.", FEWEST_DAYLIGHT_RAYS, MOST_DAYLIGHT_RAYS, 128),
    },
    ["walls"],
    family="interior",
    intents=("light a room through its windows with the sky", "interior exposure from daylight", "sky portals for clean interior renders"),
    nearest=(("sky", "for the sky and sun outside"), ("camera_setup", "to set an exposure by hand")),
    plan=lambda args, state: state.unknown(("object",)),
)
def daylight(ctx, args):
    walls, record = shell_of(ctx.scene, args["walls"])
    light = interior_daylight.outdoor(ctx.scene)
    if light is None:
        raise bad_args("the scene has no sky; call sky or weather first")
    names = args.get("rooms") or list(record["rooms"])
    for name in names:
        if name not in record["rooms"]:
            raise bad_args(f"{walls.name} has no room named {name}")
    windows = [o for o in record["openings"].values() if o["kind"] == "window"]
    portals = [interior_daylight.add_portal(ctx, f"{walls.name}_portal_{o['name']}", o).name for o in windows] if args["portals"] else []
    for name in (f"{walls.name}_sun_specks", f"{walls.name}_sun_beam"):
        interior_dust.remove(name)
    ctx.view_layer.update()
    cleared = clear_haze(ctx, walls.name, record)
    tracer = interior_trace.tracer(ctx, record)
    rooms = {}
    for name in names:
        openings = [o for o in record["openings"].values() if name in (o["room"], o["neighbour"])]
        rooms[name] = interior_daylight.measure_room(tracer, record["rooms"][name], openings, record["height"], light, args["grid"], args["rays"])
    dust = sun_dust(ctx, walls.name, windows, light, args, record, tracer)
    framing = None
    if "camera" in args:
        camera = ctx.scene.objects[args["camera"]]
        if camera.type != "CAMERA":
            raise bad_args(f"{camera.name} is not a camera")
        framing = interior_camera.level(camera)
        ctx.view_layer.update()
    chosen = args.get("exposure_room") or max(rooms, key=lambda key: rooms[key]["median"])
    if chosen not in rooms:
        raise bad_args(f"exposure_room {chosen} is not among the measured rooms")
    pull = interior_daylight.highlight_pull(rooms[chosen]["median"], rooms[chosen]["sun_patch"])
    exposure = camera_exposure.clamped(camera_exposure.incident_exposure(rooms[chosen]["median"]) - pull + args["compensation"])
    if args["exposure"] != "keep":
        camera_exposure.apply_view(ctx.scene.view_settings, exposure=exposure)
        if args["exposure"] == "set":
            camera_exposure.set_exposure_mode(ctx.scene, "manual", applied=exposure)
        else:
            camera_exposure.set_exposure_mode(ctx.scene, "auto", applied=exposure, metering=ROOM_METERING, compensation=args["compensation"])
        camera_exposure.apply_camera_colour(ctx.scene)
        camera_exposure.apply_white_balance(ctx.scene, interior_daylight.skylight(ctx.scene))
    unit = camera_exposure.scene_unit()
    return {
        "portals": portals,
        "dust": dust,
        "haze_cleared": cleared,
        "camera": framing,
        "rooms": {name: {key: round(value * unit, 3) if key in ("median", "mean", "minimum", "maximum", "reflected", "sun_patch") else round(value, 4)
                         for key, value in entry.items()} for name, entry in rooms.items()},
        "illuminance_unit": "lx",
        "outdoor_sky_lux": round(light["sky"] * unit, 1),
        "exposure": {"room": chosen, "value": round(exposure, 4), "highlight_pull": round(pull, 4), "ev100": round(camera_exposure.REFERENCE_EV - exposure, 4), "applied": args["exposure"], "metering": ROOM_METERING if args["exposure"] == "meter" else None},
        "standards": building_standards.describe(("reference_plane", "glazing_transmittance")),
    }


def sun_dust(ctx, walls, windows, light, args, record, tracer):
    """Specks in the sun shafts through the windows and, when asked, the faint beam haze; both replaced on every call."""
    amount = args["dust"] if args.get("dust") is not None else interior_age.amount("dust", record.get("age", interior_age.LIVED_IN))
    specks_name, beam_name = f"{walls}_sun_specks", f"{walls}_sun_beam"
    interior_dust.remove(specks_name)
    interior_dust.remove(beam_name)
    shafts = [corners for corners in (interior_dust.shaft(o, light["sun"]) for o in windows) if corners is not None]
    report = {"shafts": len(shafts), "amount": round(amount, 4), "specks": 0, "beam": None}
    if not shafts or amount <= 0.0:
        return report
    sun = light["sun"]
    points = interior_dust.speck_points(shafts, amount, args["seed"], lambda point: (tracer.trace(point, sun)[0]
                                                                                    and not tracer.near_surface(point, interior_dust.SURFACE_CLEARANCE)))
    if points:
        interior_dust.speck_mesh(ctx, specks_name, points, interior_dust.speck_material(f"{walls}_dust"))
        report["specks"] = len(points)
        report["specks_object"] = specks_name
    if args["beam"]:
        density = interior_dust.BEAM_DENSITY * amount
        interior_dust.beam_mesh(ctx, beam_name, shafts, interior_dust.beam_material(f"{walls}_beam", density))
        report["beam"] = {"object": beam_name, "density": density, "contrast_loss_per_5m": round(interior_dust.contrast_loss(density, 5.0), 6)}
    return report


def clear_haze(ctx, walls, record):
    """Outdoor haze volumes (aerial perspective) that reach into the house are cut back to its outer walls: indoors
    there is no kilometre-scale haze, and a volume inside the rooms only adds sampling noise."""
    low, high = interior_trace.house_bounds(record, 0.0)
    cleared = []
    for obj in list(ctx.scene.objects):
        if obj.type != "MESH" or obj.name.startswith(walls) or not interior_trace.volume_only(obj) or not interior_trace.overlaps(obj, low, high, math.inf):
            continue
        cutters = []
        for index, room in enumerate(record["rooms"].values()):
            builder = interior_mesh.Builder()
            builder.prism([tuple(point) for point in room["plan"]], -record.get("slab", 0.2), record["height"] + record.get("slab", 0.2))
            cutters.append(builder.to_object(ctx, f"{obj.name}_house_{index}"))
        interior_mesh.cut(ctx, obj, cutters)
        cleared.append(obj.name)
    return cleared
