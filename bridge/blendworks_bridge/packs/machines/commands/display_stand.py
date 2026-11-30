import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from ..display_stand import LETTER_SHARE, PLAQUE_HEIGHT_SHARE, TRIM_HEIGHT_SHARE, bracket_outline, default_mounts, footprint, hanging, outward_of, plinth_extent, rule, sizes
from ..engine_materials import run
from ..mesh_kit import box, boolean, new_object, prism, transformed
from ....core.errors import bad_args
from ....core.limits import MAX_COORDINATE
from ....core.registry import command
from ....core.schema import CREATES, EXISTS, number, ref, string
from ....core.util import get_object, require_free_name

PLAQUE_ASPECT = 4.5
PLAQUE_THICKNESS = 0.003
ENGRAVE_DEPTH = 0.0006
FILL = [0.012, 0.011, 0.01]
BEVEL = 0.003
TRIM_DEPTH = 0.0015
WALNUT = {"light_color": [0.075, 0.043, 0.026], "dark_color": [0.028, 0.015, 0.009], "grain": "x", "ring_density": 55.0, "roughness": 0.3}
Y_UP = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


@command(
    "display_stand",
    "Build a museum plinth under an object: walnut or lacquered base with a steel trim band, brushed plate, filleted brackets with padded saddles and an engraved plaque.",
    {
        "name": ref(string("Name of the stand; parts are named <name>_<part>."), "object", CREATES),
        "target": ref(string("Object (with its children) to stand; it is lifted onto the brackets. Its mount_points, mass and rest_on properties are used when set."),
                      "object", EXISTS),
        "text": string("Text engraved on the front plaque; none leaves the plaque off."),
        "plaque": string("Plaque metal.", ["brass", "aluminium"], "brass"),
        "base": string("Base: oiled walnut under a satin clearcoat, or black-lacquered hardwood.", ["walnut", "black"], "walnut"),
        "floor": number("World height in metres the plinth stands on; default the target's lowest point.", -MAX_COORDINATE, MAX_COORDINATE),
    },
    ["target"],
    slow=True,
    family="shapes",
    intents=("a display plinth or museum stand under a model", "an engraved name plate on a stand"),
    nearest=(("engrave", "to engrave text alone"),),
)
def display_stand(ctx, args):
    name = args.get("name", "stand")
    require_free_name(name)
    target = get_object(args["target"])
    try:
        found = footprint(target)
    except ValueError as error:
        raise bad_args(str(error)) from error
    size = sizes(found)
    floor = args.get("floor", found.frame.translation.z + found.low.z) - found.frame.translation.z
    top = floor + rule("step") + size["base"] + size["plate"]
    lift = top + rule("clearance") - found.rest
    target.location.z += lift
    mounts = [(point + Vector((0.0, 0.0, lift)), normal) for point, normal in (found.mounts or default_mounts(found))]
    materials = stand_materials(ctx, name, args)
    parts = plinth(ctx, name, found, size, floor, materials, lift)
    for index, (point, normal) in enumerate(mounts):
        parts += bracket(ctx, f"{name}_bracket_{index + 1}", point, normal, top, size["post"], materials)
    if args.get("text"):
        parts.append(plaque(ctx, name, found, size, floor, args["text"], materials))
    for obj in parts:
        obj.matrix_world = found.frame @ obj.matrix_world
    return {"name": name, "parts": [obj.name for obj in parts], "mass": round(found.mass, 2), "lift": round(lift, 5),
            "base_height": round(size["base"], 5), "mounts": len(mounts)}


def stand_materials(ctx, name, args):
    if args["base"] == "walnut":
        run(ctx, "material_procedural", name=f"{name}_base", wood=WALNUT)
    else:
        run(ctx, "material_procedural", name=f"{name}_base", paint={"color": [0.006, 0.006, 0.007], "finish": "gloss", "substrate": "primer", "wear": 0.05})
    run(ctx, "material_procedural", name=f"{name}_steel", metal={"metal": "stainless", "finish": "brushed", "scratch_direction": "x", "wear": 0.05})
    run(ctx, "material_procedural", name=f"{name}_bracket", metal={"metal": "stainless", "finish": "satin", "scratch_direction": "z", "wear": 0.05})
    run(ctx, "material_procedural", name=f"{name}_saddle", rubber={"wear": 0.1})
    if args["plaque"] == "brass":
        run(ctx, "material_procedural", name=f"{name}_plaque", brass={"polish": 0.75, "patina": 0.15, "scratch_direction": "x", "age": "handled"})
    else:
        run(ctx, "material_procedural", name=f"{name}_plaque", metal={"metal": "aluminium", "finish": "brushed", "scratch_direction": "x"})
    run(ctx, "material_procedural", name=f"{name}_fill", paint={"color": FILL, "finish": "satin", "substrate": "primer"})
    return {key: bpy.data.materials[f"{name}_{key}"] for key in ("base", "steel", "bracket", "saddle", "plaque", "fill")}


def solid_box(ctx, name, low, high, material, bevel=BEVEL):
    obj = new_object(ctx, name, box(low, high), None, 30.0)
    if bevel > 0.0:
        run(ctx, "bevel", name=obj.name, width=bevel, segments=3, angle=30.0)
    obj.data.materials.clear()
    obj.data.materials.append(material)
    return obj


def mesh_of(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    return bm


def trim_band(ctx, name, extent, low, high, material):
    (x0, y0), (x1, y1) = extent
    band = new_object(ctx, name, box((x0 - 0.0003, y0 - 0.0003, low), (x1 + 0.0003, y1 + 0.0003, high)), None, 30.0)
    boolean(ctx, band, [box((x0 + TRIM_DEPTH, y0 + TRIM_DEPTH, low - 0.001), (x1 - TRIM_DEPTH, y1 - TRIM_DEPTH, high + 0.001))], "DIFFERENCE")
    band.data.materials.append(material)
    return band


def plinth(ctx, name, found, size, floor, materials, lift):
    (x0, y0), (x1, y1) = plinth_extent(found, size)
    step = rule("step")
    foot = solid_box(ctx, f"{name}_foot", (x0 + step, y0 + step, floor), (x1 - step, y1 - step, floor + step), materials["base"], 0.0015)
    base_low, base_high = floor + step - 0.0005, floor + step + size["base"]
    base = solid_box(ctx, f"{name}_base", (x0, y0, base_low), (x1, y1, base_high), materials["base"])
    band_low = base_low + TRIM_HEIGHT_SHARE * (base_high - base_low)
    band = trim_band(ctx, f"{name}_trim", ((x0, y0), (x1, y1)), band_low, band_low + rule("trim"), materials["steel"])
    boolean(ctx, base, [mesh_of(band)], "DIFFERENCE")
    plate_low = base_high - 0.0005
    plate = solid_box(ctx, f"{name}_plate", (x0 + 0.004, y0 + 0.004, plate_low), (x1 - 0.004, y1 - 0.004, plate_low + size["plate"] + 0.0005), materials["steel"], 0.001)
    top = plate_low + size["plate"]
    relief = rule("relief")
    pockets = [box((low.x - relief, low.y - relief, low.z + lift - relief), (high.x + relief, high.y + relief, top + 0.01)) for low, high in hanging(found, top - lift)]
    for part in (plate, base):
        if pockets:
            boolean(ctx, part, [pocket.copy() for pocket in pockets], "DIFFERENCE")
    for pocket in pockets:
        pocket.free()
    return [foot, base, band, plate]


def bracket(ctx, name, point, normal, top, thickness, materials):
    outward = outward_of(normal)
    height = point.z - top
    outline = bracket_outline(height, rule("foot_share") * height, rule("neck"), rule("pad"), rule("saddle"))
    arm = new_object(ctx, name, transformed(prism(outline, -thickness / 2.0, thickness / 2.0), Y_UP), None, 30.0)
    arm.data.materials.append(materials["bracket"])
    saddle = rule("saddle")
    pad = new_object(ctx, f"{name}_saddle", box((0.0, -thickness * 0.9, height - saddle / 2.0), (rule("pad"), thickness * 0.9, height + saddle / 2.0)), None, 30.0)
    pad.data.materials.append(materials["saddle"])
    placement = Matrix.Translation((point.x, point.y, top - 0.0005)) @ Matrix.Rotation(math.atan2(outward.y, outward.x), 4, "Z")
    for obj in (arm, pad):
        obj.data.transform(placement)
    return [arm, pad]


def plaque(ctx, name, found, size, floor, text, materials):
    (x0, y0), (x1, y1) = plinth_extent(found, size)
    height = size["letter"] / LETTER_SHARE
    width = min((x1 - x0) * 0.5, height * PLAQUE_ASPECT)
    centre_x = (x0 + x1) / 2.0
    centre_z = floor + rule("step") + size["base"] * TRIM_HEIGHT_SHARE / 2.0
    face = y0 - PLAQUE_THICKNESS
    obj = solid_box(ctx, f"{name}_plaque", (centre_x - width / 2.0, face, centre_z - height / 2.0), (centre_x + width / 2.0, y0 + 0.0005, centre_z + height / 2.0),
                    materials["plaque"], 0.0008)
    run(ctx, "engrave", name=obj.name, text=text, plane={"origin": [centre_x, face, centre_z], "normal": [0.0, -1.0, 0.0], "up": [0.0, 0.0, 1.0]},
        size=size["letter"], depth=ENGRAVE_DEPTH)
    obj.data.materials.clear()
    obj.data.materials.append(materials["plaque"])
    obj.data.materials.append(materials["fill"])
    for polygon in obj.data.polygons:
        inside = abs(polygon.center.x - centre_x) < width / 2.0 - 0.0012 and abs(polygon.center.z - centre_z) < height / 2.0 - 0.0012
        if inside and face + ENGRAVE_DEPTH * 0.3 < polygon.center.y < y0 - 0.0005:
            polygon.material_index = 1
    return obj
