import math

import bpy

from ....core.errors import bad_args
from ....core.limits import HALF_TURN
from ....core.limits_parts import MAX_FOCAL_LENGTH
from ..limits_render import (STUDIO_HIGHEST_VIEW, STUDIO_LEAST_FILL, STUDIO_LEAST_RATIO, STUDIO_LOWEST_VIEW, STUDIO_MOST_FILL, STUDIO_MOST_RATIO, STUDIO_MOST_RIM,
                             STUDIO_WIDEST_LENS)
from ....core.photometry import scene_unit
from ....core.registry import COMMANDS, command
from ....core.schema import names, number, string, validate
from .. import camera_exposure
from ..studio_rig import (AMBIENT_SHARE, AMBIENT_SOURCE, BACKDROP_SOURCE, BACKDROPS, GREY_CARD_SOURCE, KEY_IRRADIANCE, RIG_SOURCE, card_irradiance, framing,
                          light_rig, subject_bounds, sweep)

STUDIO_PARTS = ("studio_sweep", "studio_key", "studio_fill", "studio_rim")
PAPER_MATERIAL = "studio_paper"
VIEWS = {"three_quarter": 35.0, "front": 0.0, "side": 90.0, "back_three_quarter": 145.0}


def run(ctx, command_name, **args):
    entry = COMMANDS[command_name]
    return entry.run(ctx, validate(entry.schema, args))


def subjects(given):
    if given:
        missing = [name for name in given if bpy.data.objects.get(name) is None]
        if missing:
            raise bad_args(f"no object {', '.join(missing)}")
        chosen = [bpy.data.objects[name] for name in given]
        return [obj for obj in chosen if obj.type == "MESH"] + [child for obj in chosen for child in obj.children_recursive if child.type == "MESH"]
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.visible_get() and obj.name not in STUDIO_PARTS]


def cleared(names_to_clear):
    replaced = []
    for name in names_to_clear:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
            replaced.append(name)
    return replaced


def sweep_mesh(ctx, verts, faces):
    mesh = bpy.data.meshes.new("studio_sweep")
    mesh.from_pydata(verts, [], faces)
    mesh.shade_smooth()
    obj = bpy.data.objects.new("studio_sweep", mesh)
    ctx.scene.collection.objects.link(obj)
    return obj


def paper(reflectance):
    material = bpy.data.materials.get(PAPER_MATERIAL) or bpy.data.materials.new(PAPER_MATERIAL)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (reflectance, reflectance, reflectance, 1.0)
    diffuse.inputs["Roughness"].default_value = 1.0
    tree.links.new(diffuse.outputs[0], output.inputs["Surface"])
    return material


@command(
    "photo_studio",
    "Calibrated photo studio around any object: seamless paper floor and backdrop, key, fill and rim softboxes, framing camera, grey-card exposure.",
    {
        "names": names("Objects to photograph. Default: every visible mesh.", min_items=0),
        "view": string("Camera side: three_quarter (front right), front, side or back_three_quarter.", list(VIEWS), "three_quarter"),
        "azimuth": number("Camera azimuth in degrees from the front (-Y) towards +X; replaces view.", -HALF_TURN, HALF_TURN),
        "elevation": number("Camera height in degrees above the object's centre; catalogue three-quarter views look down 15-30.", -STUDIO_LOWEST_VIEW, STUDIO_HIGHEST_VIEW, 25.0),
        "lens": number("Focal length in millimetres; 50-90 keeps furniture undistorted.", STUDIO_WIDEST_LENS, MAX_FOCAL_LENGTH, 70.0),
        "fill": number("Share of the frame the object fills (height or width, whichever is tighter).", STUDIO_LEAST_FILL, STUDIO_MOST_FILL, 0.82),
        "ratio": number("Key-to-fill lighting ratio: 2 soft, 4 product, 8 dramatic.", STUDIO_LEAST_RATIO, STUDIO_MOST_RATIO, 4.0),
        "rim": number("Rim light as a share of the key.", 0.0, STUDIO_MOST_RIM, 0.7),
        "backdrop": string("Paper: white, light_grey, grey or dark.", list(BACKDROPS), "light_grey"),
        "camera": string("Name of the camera to make.", None, "studio_camera"),
    },
    [],
    family="render",
    intents=("photo studio for a product shot", "seamless backdrop and studio lights", "studio lighting with key fill and rim", "neutral studio to render a chair",
             "catalogue photo of furniture"),
    nearest=(("render_final", "to render the photograph"), ("glass_studio", "for glass"),
             ("compose_place", "to generate a whole studio place (type product) with its own subject")),
)
def photo_studio(ctx, args):
    objects = subjects(args.get("names"))
    if not objects:
        raise bad_args("nothing to photograph: give names or add a visible mesh")
    low, high = subject_bounds(objects)
    azimuth = args.get("azimuth", VIEWS[args["view"]])
    frame = framing(low, high, azimuth, args["elevation"], args["lens"], args["fill"])
    replaced = cleared(list(STUDIO_PARTS) + [args["camera"]])
    ctx.view_layer.objects.active = objects[0]
    verts, faces = sweep(low, high, frame["distance"], azimuth)
    sweep_object = sweep_mesh(ctx, verts, faces)
    sweep_object.data.materials.clear()
    sweep_object.data.materials.append(paper(BACKDROPS[args["backdrop"]]))
    centre = [(a + b) / 2.0 for a, b in zip(low, high)]
    size = max(frame["size"], 0.05)
    lights = light_rig(centre, size, azimuth, args["ratio"], args["rim"])
    for light in lights:
        run(ctx, "add_light", **light)
    ambient = KEY_IRRADIANCE * AMBIENT_SHARE / math.pi
    run(ctx, "set_world", color=[1.0, 1.0, 1.0], strength=ambient)
    run(ctx, "add_camera", name=args["camera"], location=frame["location"], target=frame["target"], lens=args["lens"])
    camera = bpy.data.objects[args["camera"]]
    camera.data.sensor_fit = "VERTICAL"
    camera.data.sensor_height = 36.0
    illuminance = card_irradiance(lights, centre, frame["location"], ambient)
    exposure = camera_exposure.incident_exposure(illuminance)
    run(ctx, "camera_setup", name=args["camera"], exposure=exposure, view_transform=camera_exposure.CAMERA_VIEW_TRANSFORM, look=camera_exposure.CAMERA_LOOK)
    ctx.scene.camera = camera
    return {
        "camera": args["camera"], "replaced": replaced, "distance": round(frame["distance"], 4), "azimuth": azimuth, "elevation": args["elevation"],
        "lights": {light["name"]: round(light["energy"], 3) for light in lights},
        "grey_card": {"illuminance_lux": round(illuminance * scene_unit(), 1), "exposure": round(exposure, 3), "source": GREY_CARD_SOURCE},
        "sources": {"lights": RIG_SOURCE, "ambient": AMBIENT_SOURCE, "backdrop": BACKDROP_SOURCE},
    }
