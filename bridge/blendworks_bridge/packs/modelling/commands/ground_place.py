from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from ....core.errors import bad_args
from ....core.limits import FRACTION, MAX_RELIEF
from ....core.registry import command
from ....core.schema import boolean, names, number, point2, ref, string
from ....core.util import degrees, get_mesh_object, get_object, rounded, vec, world_coordinates
from ..ground_place_math import aligned_up_vector, compute_group_translation, filter_root_objects, slope_degrees_from_normal
from ..ground_surface import world_triangles

UP = Vector((0.0, 0.0, 1.0))
DOWN = Vector((0.0, 0.0, -1.0))
RAY_CLEARANCE = 10.0


def _collect_group(args, target):
    raw = []
    if "name" in args:
        raw.append(args["name"])
    if "names" in args:
        raw.extend(args["names"])
    if not raw:
        raise bad_args("give at least one of name or names")
    if target.name in raw:
        raise bad_args(f"target {target.name} cannot also be placed")
    objects = {obj_name: get_object(obj_name) for obj_name in dict.fromkeys(raw)}
    parent_map = {}
    for obj in objects.values():
        cur = obj
        while cur is not None and cur.name not in parent_map:
            parent_map[cur.name] = cur.parent.name if cur.parent is not None else None
            cur = cur.parent
    root_names = filter_root_objects(raw, parent_map)
    return objects[raw[0]], [objects[root_name] for root_name in root_names]


def _raycast_target(target, depsgraph, x, y):
    points, faces = world_triangles([target], depsgraph)
    tree = BVHTree.FromPolygons([Vector(point) for point in points], faces)
    max_z = float(points[:, 2].max())
    hit_loc, hit_normal, _, _ = tree.ray_cast(Vector((x, y, max_z + RAY_CLEARANCE)), DOWN)
    if hit_loc is None:
        raise bad_args(f"point ({x}, {y}) is outside the target surface {target.name}")
    normal = hit_normal.normalized()
    if normal.z < 0.0:
        normal = -normal
    return hit_loc, normal


@command(
    "ground_place",
    "Snap an object or rigid group onto a ground mesh surface by vertical raycast, with optional slope alignment and embed.",
    {
        "target": ref(string("Ground mesh object to raycast onto, in world space (modifiers included)."), "object"),
        "name": ref(string("Primary object to place on the ground surface."), "object"),
        "names": ref(names("Object names moved together as a rigid group anchored at the primary object."), "object"),
        "xy": point2("Target world [x, y] coordinates in metres; defaults to the primary object's current world X and Y."),
        "align": string("Orientation on the surface: up keeps world +Z, normal aligns +Z to the surface normal, blend mixes them by align_factor.", ["up", "normal", "blend"], "up"),
        "align_factor": number("Blend factor between upright (0) and surface normal (1) when align is blend.", 0.0, FRACTION, 0.5),
        "embed": number("Depth in metres to sink below the hit surface along world Z; negative lifts above.", -MAX_RELIEF, MAX_RELIEF, 0.0),
        "use_bottom": boolean("Seat the lowest world-Z vertex of the primary object's evaluated mesh on the surface instead of its world origin.", False),
    },
    ["target"],
    family="placement",
    intents=(
        "snap an object onto the terrain surface",
        "drop a prop or group of objects onto sloped ground",
        "seat a mesh bottom on the terrain and tilt to match the slope",
    ),
    nearest=(
        ("transform", "to move or rotate by explicit coordinates"),
        ("attach", "to place one part onto another part's anchor"),
        ("scatter", "to scatter many copies over a surface"),
    ),
)
def ground_place(ctx, args):
    target = get_mesh_object(args["target"])
    primary, roots = _collect_group(args, target)
    if args["use_bottom"] and primary.type != "MESH":
        raise bad_args(f"use_bottom requires a mesh object; {primary.name} is a {primary.type.lower()}")
    ctx.view_layer.update()
    depsgraph = ctx.depsgraph()
    origin = primary.matrix_world.translation.copy()
    x, y = (float(args["xy"][0]), float(args["xy"][1])) if "xy" in args else (float(origin.x), float(origin.y))
    hit_loc, normal = _raycast_target(target, depsgraph, x, y)
    slope = slope_degrees_from_normal((normal.x, normal.y, normal.z))
    if args["align"] != "up":
        target_up = Vector(aligned_up_vector((normal.x, normal.y, normal.z), args["align"], args["align_factor"]))
        rotation = UP.rotation_difference(target_up).to_matrix().to_4x4()
        turn = Matrix.Translation(origin) @ rotation @ Matrix.Translation(-origin)
        for root in roots:
            root.matrix_world = turn @ root.matrix_world
        ctx.view_layer.update()
    bottom_z = None
    if args["use_bottom"]:
        coords = world_coordinates(primary, ctx.depsgraph())
        if len(coords) == 0:
            raise bad_args(f"{primary.name} has no vertices")
        bottom_z = float(coords[:, 2].min())
    anchor = primary.matrix_world.translation
    delta = Vector(compute_group_translation(
        (anchor.x, anchor.y, anchor.z),
        (hit_loc.x, hit_loc.y, hit_loc.z),
        args["embed"],
        bottom_z=bottom_z,
    ))
    shift = Matrix.Translation(delta)
    for root in roots:
        root.matrix_world = shift @ root.matrix_world
    ctx.view_layer.update()
    return {
        "target": target.name,
        "placed": [root.name for root in roots],
        "hit_point": vec(hit_loc),
        "hit_normal": vec(normal),
        "slope_degrees": rounded(slope),
        "location": vec(primary.matrix_world.translation),
        "rotation": degrees(primary.matrix_world.to_euler("XYZ")),
    }
