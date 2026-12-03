import bpy

from ..limits_wood import LEAST_TEXTURE, LOD_LEVELS
from ....core.errors import bad_args
from ....core.limits import FRACTION, MAX_BAKE_SIZE
from ....core.registry import command
from ....core.schema import array, integer, number, ref, string
from ..prop_build import run

CHANNELS = ["base_color", "roughness", "normal", "ao"]
MIP_SHARE = 4.0 / 3.0
BYTES_PER_TEXEL = 4
LOD_RATIOS = [0.45, 0.15]


def parts_under(root_name):
    root = bpy.data.objects.get(root_name)
    if root is None:
        raise bad_args(f"no object {root_name}; give the root of an assembled piece (wood_assemble)")
    parts = [obj for obj in root.children_recursive if obj.type == "MESH"]
    if not parts:
        raise bad_args(f"{root_name} has no mesh parts")
    return root, parts


def joined(ctx, root, parts):
    name = f"{root.name}_mesh"
    if f"{name}_LOD0" in bpy.data.objects or name in bpy.data.objects:
        raise bad_args(f"{name} already exists")
    copies = []
    for part in parts:
        copy = part.copy()
        copy.data = part.data.copy()
        ctx.scene.collection.objects.link(copy)
        copy.parent = None
        copy.matrix_world = part.matrix_world.copy()
        copies.append(copy)
    with bpy.context.temp_override(active_object=copies[0], selected_editable_objects=copies, selected_objects=copies):
        bpy.ops.object.join()
    lod0 = copies[0]
    lod0.name = name
    lod0.data.name = name
    return lod0


def triangles(obj):
    return sum(len(polygon.vertices) - 2 for polygon in obj.data.polygons)


@command(
    "wood_export",
    "Export an assembled wood piece as a game asset: PBR textures baked from its finish, LOD0 as its closed parts, joined LODs, .glb files; reports triangles and texture memory per level.",
    {
        "name": ref(string("Root of the assembled piece (from wood_assemble)."), "object"),
        "path": string("Path of the .glb inside the workspace."),
        "size": integer("Texture size in pixels.", LEAST_TEXTURE, MAX_BAKE_SIZE, 2048),
        "ratios": array(number("Triangle share of the level against LOD0.", None, FRACTION, None, 0.0), "Triangle share of each LOD after LOD0.", 1, LOD_LEVELS, LOD_RATIOS),
    },
    ["name", "path"],
    slow=True,
    family="export",
    intents=("export the chair for a game engine with LODs", "bake the wood into textures and export a glb"),
    nearest=(("export", "to write a scene without baking"),),
)
def wood_export(ctx, args):
    root, parts = parts_under(args["name"])
    baked = run(ctx, "bake", names=[part.name for part in parts], channels=CHANNELS, size=args["size"], prefix=root.name, rewire=True, overwrite=True)
    lod0 = joined(ctx, root, parts)
    stem = lod0.name
    lods = run(ctx, "generate_lods", names=[stem], count=len(args["ratios"]), ratios=args["ratios"], rename_source=True)
    names = [f"{stem}_LOD{level}" for level in range(len(args["ratios"]) + 1)]
    stem, _, extension = args["path"].rpartition(".")
    files = [args["path"] if level == 0 else f"{stem}_LOD{level}.{extension}" for level in range(len(names))]
    for level, (name, path) in enumerate(zip(names, files)):
        run(ctx, "export", path=path, names=[part.name for part in parts] if level == 0 else [name])
    memory = sum(image.size[0] * image.size[1] * BYTES_PER_TEXEL for image in (bpy.data.images[name] for name in baked["images"])) * MIP_SHARE
    counts = [sum(triangles(part) for part in parts)] + [triangles(bpy.data.objects[name]) for name in names[1:]]
    levels = [{"name": name, "file": path, "triangles": count, "texture_bytes": int(memory)} for name, path, count in zip(names, files, counts)]
    bpy.data.objects[names[0]].hide_set(True)
    bpy.data.objects[names[0]].hide_render = True
    size = [round(float(value), 4) for value in bpy.data.objects[names[0]].dimensions]
    for name in names[1:]:
        bpy.data.objects[name].hide_set(True)
        bpy.data.objects[name].hide_render = True
    spec = {"name": f"{root.name} game asset", "format": "glb", "size": {axis: [round(value * 0.98, 4), round(value * 1.02, 4)] for axis, value in zip("xyz", size)},
            "origin": "bottom-centre", "manifold": True, "triangles": {"max": levels[0]["triangles"]}, "uv": {"required": True, "maxOverlap": 0.01},
            "textures": {"required": ["baseColor", "metallicRoughness", "normal", "occlusion"], "maxGpuBytes": int(memory) + 1}, "views": ["front", "three-quarter"]}
    return {"path": args["path"], "levels": levels, "textures": baked["images"], "texture_bytes": int(memory), "lod_errors": lods["levels"], "spec": spec}
