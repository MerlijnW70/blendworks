"""Transform commands: transform, apply_transform and set_origin."""

from mathutils import Matrix, Vector

from ....core.errors import bad_args
from ....core.registry import command
from ....core.limits import MAX_SCALE_FACTOR
from ....core.schema import boolean, names, ref, string, vector3
from ....core.util import bounds_of, compensate_children, degrees, euler_from_degrees, evaluated_points, get_mesh_object
from ....core.util import get_object, vec
from ..ground_place_math import filter_root_objects

TRANSFORMABLE_DATA = ("MESH", "CURVE")


def _collect_group(args):
    raw = []
    if "name" in args:
        raw.append(args["name"])
    if "names" in args:
        raw.extend(args["names"])
    if not raw:
        raise bad_args("give at least one of name or names")
    objects = {obj_name: get_object(obj_name) for obj_name in dict.fromkeys(raw)}
    parent_map = {}
    for obj in objects.values():
        cur = obj
        while cur is not None and cur.name not in parent_map:
            parent_map[cur.name] = cur.parent.name if cur.parent is not None else None
            cur = cur.parent
    root_names = filter_root_objects(raw, parent_map)
    return objects[raw[0]], [objects[root_name] for root_name in root_names]


@command(
    "transform",
    "Set (or with relative, add to) an object's or group's location in metres, rotation in degrees and scale.",
    {
        "name": ref(string("Object to transform."), "object"),
        "names": ref(names("Objects to transform together as a group."), "object"),
        "location": vector3("Location in metres."),
        "rotation": vector3("Euler XYZ rotation in degrees."),
        "scale": vector3("Scale factors; none may be zero.", minimum=-MAX_SCALE_FACTOR, maximum=MAX_SCALE_FACTOR),
        "relative": boolean("Add location and rotation, and multiply scale, instead of setting them.", False),
    },
    [],
    family="objects",
    intents=("move, rotate or scale an object", "scale an object by a factor along an axis", "set position, rotation or size of an object", "place an object at a location", "rotate an object by an angle about an axis"),
    nearest=(("transform_selection", "to move faces or vertices inside a mesh"),),
)
def transform(ctx, args):
    primary, roots = _collect_group(args)
    if not any(key in args for key in ("location", "rotation", "scale")):
        raise bad_args("give at least one of location, rotation, scale")
    if "scale" in args and any(factor == 0 for factor in args["scale"]):
        raise bad_args("scale factors must not be zero")
    relative = args["relative"]
    for obj in roots:
        if "location" in args:
            offset = Vector(args["location"])
            obj.location = obj.location + offset if relative else offset
        if "rotation" in args:
            obj.rotation_mode = "XYZ"
            current = degrees(obj.rotation_euler) if relative else [0.0, 0.0, 0.0]
            obj.rotation_euler = euler_from_degrees([a + b for a, b in zip(current, args["rotation"])])
        if "scale" in args:
            factors = Vector(args["scale"])
            obj.scale = Vector([a * b for a, b in zip(obj.scale, factors)]) if relative else factors
    result = {
        "name": primary.name,
        "location": vec(primary.location),
        "rotation": degrees(primary.rotation_euler),
        "scale": vec(primary.scale),
    }
    if "names" in args:
        result["transformed"] = [obj.name for obj in roots]
    return result


@command(
    "apply_transform",
    "Bake an object's location, rotation and/or scale into its mesh so they become zero, zero and one.",
    {
        "name": ref(string("Mesh or curve object."), "object"),
        "location": boolean("Apply the location.", False),
        "rotation": boolean("Apply the rotation.", True),
        "scale": boolean("Apply the scale.", True),
    },
    ["name"],
    family="objects",
    intents=("freeze rotation and scale into the mesh", "reset scale to one keeping the shape"),
    nearest=(("apply_modifier", "to make modifiers permanent"),),
)
def apply_transform(ctx, args):
    obj = editable_data_object(args["name"])
    location, rotation, scale = obj.matrix_basis.decompose()
    keep_location = Matrix.Identity(4) if args["location"] else Matrix.Translation(location)
    keep_rotation = Matrix.Identity(4) if args["rotation"] else rotation.to_matrix().to_4x4()
    keep_scale = Matrix.Identity(4) if args["scale"] else Matrix.Diagonal(scale.to_4d())
    new_basis = keep_location @ keep_rotation @ keep_scale
    data_matrix = new_basis.inverted() @ obj.matrix_basis
    bake(obj, data_matrix)
    obj.matrix_basis = new_basis
    compensate_children(obj, data_matrix)
    ctx.view_layer.update()
    return {
        "name": obj.name,
        "location": vec(obj.location),
        "rotation": degrees(obj.rotation_euler),
        "scale": vec(obj.scale),
        "dimensions": vec(obj.dimensions),
    }


@command(
    "set_origin",
    "Move an object's origin without moving its geometry: to its bounds centre, its bottom centre, or the cursor.",
    {
        "name": ref(string("Mesh object."), "object"),
        "to": string(
            "geometry_centre: centre of the bounds (modifiers included); bottom_centre: centre of the bounds in X and Y at the lowest Z "
            "in world space; cursor: the 3D cursor or point.",
            ["geometry_centre", "bottom_centre", "cursor"],
        ),
        "point": vector3("World point in metres used with to=cursor instead of the scene's 3D cursor."),
    },
    ["name", "to"],
    family="objects",
    intents=("move the pivot point", "origin to bottom centre, centre or cursor"),
    nearest=(("transform", "to move the object itself"),),
)
def set_origin(ctx, args):
    obj = editable_data_object(args["name"], mesh_only=True)
    if "point" in args and args["to"] != "cursor":
        raise bad_args("point applies only to to=cursor")
    world = obj.matrix_world.copy()
    points = evaluated_points(obj, ctx.depsgraph())
    if not points and args["to"] != "cursor":
        raise bad_args(f"{obj.name} has no vertices")
    if args["to"] == "geometry_centre":
        low, high = bounds_of([world.inverted() @ point for point in points])
        local_point = (low + high) / 2
    elif args["to"] == "bottom_centre":
        low, high = bounds_of(points)
        world_point = Vector(((low.x + high.x) / 2, (low.y + high.y) / 2, low.z))
        local_point = world.inverted() @ world_point
    else:
        world_point = Vector(args["point"]) if "point" in args else ctx.scene.cursor.location.copy()
        local_point = world.inverted() @ world_point
    shift = Matrix.Translation(-local_point)
    bake(obj, shift)
    obj.matrix_basis = obj.matrix_basis @ Matrix.Translation(local_point)
    compensate_children(obj, shift)
    ctx.view_layer.update()
    return {"name": obj.name, "origin": vec(obj.matrix_world.translation), "location": vec(obj.location)}


def editable_data_object(name, mesh_only=False):
    obj = get_mesh_object(name) if mesh_only else get_object(name)
    if obj.type not in TRANSFORMABLE_DATA:
        raise bad_args(f"{name} is a {obj.type.lower()}; only meshes and curves can be changed this way")
    if obj.data.users > 1:
        raise bad_args(f"{name} shares its data with other objects; duplicate it without linking first")
    return obj


def bake(obj, matrix):
    obj.data.transform(matrix)
    obj.data.update()
