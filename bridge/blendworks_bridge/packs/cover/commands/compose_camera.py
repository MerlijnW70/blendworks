"""The compose_camera command: place a camera on walkable ground the way a photographer would, by sight and composition."""

import math

import bpy
import numpy
from mathutils import Matrix, Vector

from ...render import camera_compose, camera_device, camera_frame, camera_reach, camera_rules
from ...render.camera_cover import CoverGrid
from ...render.camera_sight import Sight, hidden, instance_boxes, see_through
from ..cover_populations import MAX_POPULATIONS, POPULATION
from ..cover_presets import PRESET_POPULATIONS
from ....core.errors import bad_args
from ....core.limits import FRACTION, LEAST_CAMERA_MILLIMETRES, LEAST_EYE_HEIGHT, MAX_DENSITY_SCALE, MAX_EYE_HEIGHT, MAX_FOCAL_LENGTH, MAX_SEARCH_DISTANCE, MAX_SEED
from ....core.registry import command
from ....core.schema import ENSURES, EXISTS, check, array, boolean, integer, length, names, number, obj, point3, ref, string
from ....core.util import get_object, link_object, require_free_name, vec

COVER = obj(
    {
        "target": ref(string("Mesh object the cover will grow on."), "object", EXISTS),
        "preset": string("Populations to start from, as ground_cover takes them.", list(PRESET_POPULATIONS)),
        "populations": array({"type": "object", "description": "A population as ground_cover takes it.", "properties": {}, "required": [], "additionalProperties": True}, "Layers of ground cover, as ground_cover takes them; each is checked against ground_cover's population schema.", 1, MAX_POPULATIONS),
        "density_scale": number("Multiply every density, as ground_cover does.", exclusive_minimum=0.0, maximum=MAX_DENSITY_SCALE, default=1.0),
        "succession": number("Waterside succession, as ground_cover takes it.", 0.0, FRACTION),
        "seed": integer("Seed of the meadow fields when they are computed here.", 0, MAX_SEED, 0),
    },
    ["target"],
)
COVER["description"] = "The ground_cover call that will follow: its occlusion is predicted from each population's density and blade or leaf area."


def pair(description, low, high, default):
    return array({"type": "number", "minimum": low, "maximum": high}, description, 2, 2, default)


def ordered(args):
    problems = []
    for key in ("eye_height", "lens", "distance"):
        if key in args and args[key][0] > args[key][1]:
            problems.append({"argument": f"args.{key}", "value": args[key], "message": f"args.{key} must run from low to high"})
    if not args.get("subject") and "point" not in args:
        problems.append({"argument": "args.subject", "value": None, "message": "give a subject (objects) or a point"})
    if args.get("subject") and "point" in args:
        problems.append({"argument": "args.point", "value": args["point"], "message": "give a subject or a point, not both"})
    if "cover" in args and "preset" not in args["cover"] and "populations" not in args["cover"]:
        problems.append({"argument": "args.cover", "value": args["cover"], "message": "args.cover needs a preset or populations"})
    for index, entry in enumerate(args.get("cover", {}).get("populations", [])):
        problems.extend(check(POPULATION, entry, f"args.cover.populations[{index}]")[1])
    return problems


@command(
    "compose_camera",
    "Place a camera like a photographer: search walkable stands around a subject, check sight, foreground and must-see features, score thirds, light, lines.",
    {
        "name": ref(string("Camera object to create, or an existing camera to move.", default="Camera"), "object", ENSURES),
        "subject": ref(names("Objects the shot is of; they are framed whole."), "object", EXISTS),
        "point": point3("A point the shot is of, instead of objects."),
        "radius": length("With point: how far around it must show, in metres.", 1.0),
        "ground": ref(names("Ground objects one may stand on."), "object", EXISTS),
        "must_see": names("Features that must take a share of the frame: water, horizon, or object names."),
        "anchors": ref(names("Objects that count as a foreground anchor; default every object that is not ground, water or subject."), "object", EXISTS),
        "eye_height": pair("Lowest and highest eye height above the ground, in metres.", LEAST_EYE_HEIGHT, MAX_EYE_HEIGHT, [1.2, 1.7]),
        "lens": pair("Shortest and longest focal length in millimetres, on the sensor of the camera being moved (36 mm for a new one).", LEAST_CAMERA_MILLIMETRES, MAX_FOCAL_LENGTH, [16.0, 85.0]),
        "distance": pair("Nearest and farthest stand from the subject's middle, in metres. Default: from the subject's size and the lens range.", 0.0, MAX_SEARCH_DISTANCE, None),
        "sun": string("The light wanted: backlit (sun ahead), side, front (sun behind the camera), or any, which prefers side or back light.", list(camera_rules.SUN_RELATIONS), "any"),
        "horizon": string("Where the horizon goes: third (the nearer third), lower_third, upper_third, middle (mirror symmetry), above (out of the top of the frame, for a close view of the ground or water) or free.", list(camera_compose.HORIZONS), "third"),
        "cover": COVER,
        "active": boolean("Make it the scene's active camera.", True),
    },
    ["ground"],
    rules=ordered,
    slow=True,
    family="photography",
    intents=("place a camera like a photographer", "find a camera stand with an open foreground and the subject on a third", "frame a subject whole with water or the horizon in view"),
    nearest=(("add_camera", "to place a camera by hand"), ("camera_setup", "to set its exposure and depth of field")),
)
def compose_camera(ctx, args):
    for name in args.get("subject", []) + args.get("anchors", []) + args["ground"]:
        get_object(name)
    for name in args["ground"]:
        if bpy.data.objects[name].type != "MESH":
            raise bad_args(f"ground {name} is not a mesh object")
    existing = bpy.data.objects.get(args["name"])
    if existing is not None and existing.type != "CAMERA":
        raise bad_args(f"{args['name']} exists and is not a camera")
    if "must_see" in args:
        for feature in args["must_see"]:
            if feature not in ("water", "horizon") and feature not in bpy.data.objects:
                raise bad_args(f"must_see {feature} is neither water, horizon nor an object")
    scene = ctx.scene
    aspect = scene.render.resolution_x * scene.render.pixel_aspect_x / max(scene.render.resolution_y * scene.render.pixel_aspect_y, 1e-9)
    request = camera_compose.Request(args, aspect, camera_device.sensor_width(existing, camera_frame.SENSOR))
    skip = [obj for obj in see_through(scene) if obj is not existing]
    heavy, boxes = instance_boxes(ctx.view_layer.depsgraph, {obj.name for obj in skip})
    with hidden(ctx.view_layer, skip + [bpy.data.objects[name] for name in heavy]):
        depsgraph = ctx.view_layer.depsgraph
        cover = CoverGrid(args["cover"]["target"], {key: value for key, value in args["cover"].items() if key != "target"}, depsgraph, scene) if "cover" in args else None
        subject = camera_compose.subject_points(args.get("subject", []), args.get("point"), args["radius"], depsgraph, boxes)
        sight = Sight(scene, ctx.view_layer, args["ground"], args.get("subject", []), cover, boxes)
        if not args.get("subject"):
            subject = (subject[0], sight.on_surfaces(subject[1]), subject[2])
        lines = numpy.concatenate([camera_compose.water_lines(scene), camera_compose.path_lines(args["ground"])])
        point = (None, 0.0) if args.get("subject") else (numpy.asarray(args["point"], dtype=float), args["radius"])
        composer = camera_compose.Composer(scene, sight, request, subject, lines, camera_compose.toward_sun(scene), point)
        best = composer.search()
    frame = best["frame"]
    camera = place_camera(ctx, args, existing, frame)
    return {
        "name": camera.name,
        "location": vec(camera.location),
        "target": [round(value, 4) for value in frame.look_at()],
        "lens": frame.focal,
        "tilt": round(math.degrees(frame.tilt), 2),
        "eye_height": best["eye_height"],
        "total": round(best["total"], 4),
        "scores": {key: None if value is None else round(value, 4) for key, value in best["scores"].items()},
        "weights": camera_rules.weights(args.get("must_see", []), args["sun"]),
        "checks": {"subject_visible": round(best["subject_visible"], 4), "foreground_open": round(best["foreground_open"], 4),
                   "foreground_plants": round(best["foreground_plants"], 3), "crossing_plants": round(best["crossing_plants"], 3),
                   "must_see": {key: round(value, 4) for key, value in best["must_see"].items()}, "margin": camera_compose.MARGIN},
        "shown": best["shown"],
        "searched": composer.searched,
        "refused": composer.refused,
        "boxed": heavy,
    }


def place_camera(ctx, args, existing, frame):
    if existing is None:
        require_free_name(args["name"])
        data = bpy.data.cameras.new(args["name"])
        camera = link_object(ctx, args["name"], data)
    else:
        camera = existing
    data = camera.data
    data.lens = frame.focal
    data.sensor_width = frame.sensor
    data.sensor_fit = "AUTO"
    data.clip_start = 0.01
    axes = Matrix((Vector(frame.right), Vector(frame.up), Vector(-frame.forward))).transposed()
    camera.matrix_world = Matrix.Translation(Vector(frame.eye)) @ axes.to_4x4()
    ctx.view_layer.update()
    data.clip_end = camera_reach.covering_clip(ctx.scene, ctx.view_layer, camera, camera_reach.LEAST_CLIP)
    if args["active"]:
        ctx.scene.camera = camera
    return camera
