"""The trim command: skirting boards along a room's walls, stopping at doorways, and a cornice at the ceiling, aged."""

import bpy

from .. import building_standards, interior_age, interior_masks, interior_mesh, joinery_door, joinery_materials, room_build, trim_build
from ....core.errors import bad_args
from ..joinery_frame import shell_of
from ....core.limits import FRACTION, MAX_SEED
from ..limits_interior import THICKEST_PROFILE, THINNEST_PROFILE
from ....core.registry import command
from ....core.schema import EXISTS, boolean, color, integer, names, number, ref, string

SKIRTING_THICKNESS = 0.018
CONTACT_REACH = 0.9
SHOE_STRIKE = 0.03
SHOE_SOURCE = ("shoe soles and toe caps strike a skirting in its lowest few centimetres, chair and table legs a little higher; marks thin out "
               "upwards with a scale of about 3 cm (estimate from shoe sole and toe-cap heights of 1-5 cm)")
MARK_SOFTNESS = 0.09
BACKGROUND_TRAFFIC = 0.3


def strike_height(graph, base):
    z = graph.node("ShaderNodeSeparateXYZ", {"Vector": interior_masks.position(graph)}).outputs["Z"]
    above = graph.math("SUBTRACT", z, base + 0.001)
    falling = graph.math("EXPONENT", graph.math("MULTIPLY", above, -1.0 / SHOE_STRIKE))
    return graph.math("MULTIPLY", falling, graph.math("GREATER_THAN", above, 0.0))


def streaks(graph, base, seed, threshold):
    point = graph.vector_math("ADD", interior_masks.position(graph), [seed * 0.73, seed * 1.31, seed * 0.29])
    long_marks = graph.noise(graph.vector_math("MULTIPLY", point, [5.0, 5.0, 60.0]), 1.0, detail=3.0, roughness=0.55).outputs["Factor"]
    short_marks = graph.noise(graph.vector_math("MULTIPLY", point, [18.0, 18.0, 110.0]), 1.0, detail=2.0, roughness=0.5).outputs["Factor"]
    cluster = graph.noise(graph.vector_math("MULTIPLY", point, [1.2, 1.2, 1.2]), 1.0, detail=2.0).outputs["Factor"]
    shift = graph.math("MULTIPLY_ADD", cluster, -0.2, threshold)
    marks = graph.math("MAXIMUM", graph.math("SUBTRACT", long_marks, shift), graph.math("SUBTRACT", short_marks, graph.math("ADD", shift, 0.03)))
    marks = graph.math("DIVIDE", marks, MARK_SOFTNESS, clamp=True)
    pressure = graph.map_range(graph.noise(graph.vector_math("MULTIPLY", point, [7.0, 7.0, 7.0]), 1.0).outputs["Factor"], 0.3, 0.75, 0.2, 1.0)
    return graph.math("MULTIPLY", graph.math("MULTIPLY", marks, pressure), strike_height(graph, base))


def scuffs(material, base, contacts, colour, age, seed):
    """Wear where shoes, vacuum cleaners and chair legs meet the board: sparse short horizontal rubber marks and
    scraped, paler paint near doorways and furniture, and a thin dirt line along the floor."""
    amount = interior_age.amount("scratches", age)
    if amount <= 0.0:
        return
    near = (lambda graph: interior_masks.points_mask(graph, contacts, CONTACT_REACH)) if contacts else (lambda graph: graph.value(0.0))

    def rubber(graph):
        anywhere = graph.math("MULTIPLY", streaks(graph, base, seed, 0.74), BACKGROUND_TRAFFIC)
        close = graph.math("MULTIPLY", streaks(graph, base, seed + 3, 0.66), near(graph))
        return graph.math("MAXIMUM", anywhere, close)

    def scraped(graph):
        return graph.math("MULTIPLY", streaks(graph, base, seed + 7, 0.68), near(graph))

    interior_masks.layer(material, {"rubber": {}}, rubber, min(1.0, 0.9 * amount), kind="contact")
    interior_masks.layer(material, {"paint": {"color": [min(1.0, value * 0.92 + 0.05) for value in colour], "finish": "matte", "substrate": "undercoat"}},
                         scraped, min(1.0, amount))

    def floor_line(graph):
        z = graph.node("ShaderNodeSeparateXYZ", {"Vector": interior_masks.position(graph)}).outputs["Z"]
        return interior_masks.breakup(graph, graph.map_range(z, base + 0.006, base + 0.001), 20.0, 0.8, seed + 11)

    interior_masks.layer(material, joinery_materials.dust_film(), floor_line, 0.8 * interior_age.amount("dust", age))


def contact_points(record, name, furniture, base):
    points = []
    for opening in record["openings"].values():
        if name in (opening["room"], opening["neighbour"]) and opening["sill"] <= 1e-6:
            for side in (-1.0, 1.0):
                points.append((opening["centre"][0] + opening["direction"][0] * side * (opening["width"] / 2.0 + 0.2),
                               opening["centre"][1] + opening["direction"][1] * side * (opening["width"] / 2.0 + 0.2), base))
    for item in furniture:
        obj = bpy.data.objects.get(item)
        if obj is None:
            raise bad_args(f"no object named {item}")
        points.append((obj.matrix_world.translation.x, obj.matrix_world.translation.y, base))
    return points


@command(
    "trim",
    "Skirting boards along every wall of a room, stopping at doorways and architraves, and a cove cornice at the ceiling; scuffed with age.",
    {
        "walls": ref(string("Walls object made by the room command."), "object", EXISTS),
        "room": string("Room to trim."),
        "skirting_height": number("Skirting height in metres.", THINNEST_PROFILE, THICKEST_PROFILE, building_standards.value("skirting_height")),
        "cornice": number("Cornice size in metres; 0 leaves the ceiling joint bare.", 0.0, THICKEST_PROFILE, 0.08),
        "skirting": boolean("Build the skirting boards.", True),
        "color": color("Paint colour of the trim, linear RGB.", joinery_materials.PAINT, False),
        "furniture": names("Furniture whose legs and backs knock the skirting near them.", 0),
        "age": number("Age from 0, new, to 1, old and neglected. Default: the room's age.", 0.0, FRACTION),
        "seed": integer("Seed of the scuffs.", 0, MAX_SEED, 0),
    },
    ["walls", "room"],
    family="interior",
    intents=("skirting boards along the walls", "cornice or crown moulding at the ceiling"),
    nearest=(("wall_finish", "for the wall surface"), ("door", "for architraves around doors")),
    plan=lambda args, state: state.unknown(("object", "material")),
)
def trim(ctx, args):
    walls, record = shell_of(ctx.scene, args["walls"])
    name = args["room"]
    if name not in record["rooms"]:
        raise bad_args(f"{walls.name} has no room named {name}")
    room = record["rooms"][name]
    age = interior_age.of(record, args)
    clear = [tuple(point) for point in room["clear"]]
    base = room.get("finish", {}).get("top", 0.0)
    material = joinery_materials.paint(ctx, f"{name}_trim", age, args["color"])
    scuffs(material, base, contact_points(record, name, args.get("furniture", []), base), args["color"], age, args["seed"])
    joinery_materials.up_facing_dust(material, age, 0.6)
    doorways = [o for o in record["openings"].values() if name in (o["room"], o["neighbour"]) and o["sill"] <= 1e-6]
    result = {"material": material.name, "age": age}
    for part in ("skirting", "cornice"):
        target = f"{name}_{part}"
        if target in bpy.data.objects:
            bpy.data.objects.remove(bpy.data.objects[target])
    if args["skirting"]:
        builder = interior_mesh.Builder()
        widen = {"door": joinery_door.ARCHITRAVE, "opening": 0.0}
        runs = trim_build.runs(clear, doorways, widen)
        profile = trim_build.skirting_profile(args["skirting_height"], SKIRTING_THICKNESS)
        length = sum(trim_build.sweep(builder, run, profile, base, 0) for run in runs)
        obj = builder.to_object(ctx, f"{name}_skirting", [material])
        interior_mesh.metre_uvs(obj.data)
        result["skirting"] = {"name": obj.name, "runs": len(runs), "length": round(length, 4),
                              "paths": [[list(point) for point in run["points"]] for run in runs]}
    if args["cornice"] > 0.0:
        builder = interior_mesh.Builder()
        trim_build.sweep(builder, {"points": clear, "closed": True}, trim_build.cornice_profile(args["cornice"]), record["height"], 0)
        obj = builder.to_object(ctx, f"{name}_cornice", [material])
        interior_mesh.metre_uvs(obj.data)
        result["cornice"] = obj.name
    room["trim"] = {key: result[key]["name"] if isinstance(result.get(key), dict) else result.get(key) for key in ("skirting", "cornice")}
    interior_mesh.store(walls, room_build.SHELL_PROPERTY, record)
    result["standards"] = building_standards.describe(("skirting_height",))
    return result
