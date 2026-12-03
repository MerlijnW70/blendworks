import bpy

from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import EXISTS, number, ref, string
from ..glass_calls import run
from ..glass_studio import LIGHTINGS, framing, light_rig, subject_bounds, sweep_backdrop
from ..glass_piece import piece_object
from ..glass_shader import fresh, node
from ....core.limits_parts import MAX_FOCAL_LENGTH
from ..limits_glass import LEAST_FILL, LEAST_LENS, MOST_ELEVATION, MOST_FILL, MOST_FRAME_OFFSET

VELVET = [0.012, 0.012, 0.013]
VELVET_SOURCE = "estimate: black velvet reflects about 1 % diffusely and has no specular sheen at these angles"


def velvet_backdrop(obj):
    material = fresh("studio_velvet")
    tree = material.node_tree
    output = node(tree, "ShaderNodeOutputMaterial", (200, 0))
    diffuse = node(tree, "ShaderNodeBsdfDiffuse", (0, 0))
    diffuse.inputs["Color"].default_value = VELVET + [1.0]
    tree.links.new(diffuse.outputs[0], output.inputs["Surface"])
    obj.data.materials.clear()
    obj.data.materials.append(material)


def subject_objects(name):
    obj = piece_object(name)
    return [obj] + [child for child in obj.children if child.type == "MESH"]


STUDIO_LIGHTS = ["strip_left", "strip_right", "back_glow", "top_rim", "soft_key", "spark_key", "soft_top"]


def cleared_studio(names):
    replaced = []
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            replaced.append(name)
            if data is not None and data.users == 0:
                if isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                elif isinstance(data, bpy.types.Light):
                    bpy.data.lights.remove(data)
                elif isinstance(data, bpy.types.Camera):
                    bpy.data.cameras.remove(data)
    return replaced


CAUSTICS_SOURCE = "light focused through glass onto the sweep (shadow caustics) is traced from the small lights with manifold next-event estimation, which finds refracted paths that camera paths alone miss"


def shadow_caustics(objects, sweep, lights):
    if not lights:
        return
    for obj in objects:
        obj.cycles.is_caustics_caster = True
    sweep.cycles.is_caustics_receiver = True
    for light in lights:
        light.data.cycles.is_caustics_light = True


@command(
    "glass_studio",
    "Photograph a glass piece as museum catalogues do: dark sweep, strip lights, a long-lens camera framed on the piece; calling it again replaces its studio.",
    {
        "name": ref(string("Glass piece to photograph."), "object", EXISTS),
        "elevation": number("Camera height above the piece's centre, in degrees down onto it; 5-15 shows the rim as a thin ellipse.", 0.0, MOST_ELEVATION, 10.0),
        "lens": number("Focal length in millimetres; 85-105 keeps glass undistorted.", LEAST_LENS, MAX_FOCAL_LENGTH, 100.0),
        "fill": number("Share of the frame height the piece fills.", LEAST_FILL, MOST_FILL, 0.75),
        "offset": number("Shift of the piece from the frame centre, as a share of the frame width.", -MOST_FRAME_OFFSET, MOST_FRAME_OFFSET, 0.06),
        "camera": string("Name of the camera to make.", None, "studio_camera"),
        "lighting": string("dark_field: lit from behind, for clear glass and canes; soft_front adds a strip box in front for coloured, cased and opal glass; sparkle adds small hard lights for cut crystal.", list(LIGHTINGS), "dark_field"),
    },
    ["name"],
    family="glass",
    intents=("photograph the glass in a studio", "museum glass photo lighting", "dark field glass photography"),
    nearest=(("render_final", "to render the photograph"),),
)
def glass_studio(ctx, args):
    objects = subject_objects(args["name"])
    low, high = subject_bounds(objects)
    frame = framing(low, high, args["elevation"], args["lens"], args["fill"])
    replaced = cleared_studio([args["camera"], "studio_sweep"] + STUDIO_LIGHTS)
    ctx.view_layer.objects.active = objects[0]
    verts, faces = sweep_backdrop(frame["distance"], frame["height"])
    run(ctx, "mesh_from_data", name="studio_sweep", vertices=verts, faces=faces)
    run(ctx, "shade_smooth", name="studio_sweep")
    velvet_backdrop(bpy.data.objects["studio_sweep"])
    lights = light_rig((low + high) / 2.0, frame["height"], frame["width"], args["lighting"])
    for light in lights:
        run(ctx, "add_light", **light)
    shadow_caustics(objects, bpy.data.objects["studio_sweep"], [bpy.data.objects[light["name"]] for light in lights if light["type"] in ("spot", "point")])
    run(ctx, "add_camera", name=args["camera"], location=frame["location"], target=frame["target"], lens=args["lens"])
    run(ctx, "camera_setup", name=args["camera"], exposure=0.0, shift_x=-args["offset"])
    return {"replaced": replaced, "camera": args["camera"], "distance": round(frame["distance"], 4), "subject_height": round(frame["height"], 4),
            "elevation": args["elevation"], "lens": args["lens"]}
