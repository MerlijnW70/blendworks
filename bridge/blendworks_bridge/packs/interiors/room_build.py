"""Room shell builder: wall rings joined into one solid, openings cut through it, inside and outside faces, floors and ceilings."""

from . import building_standards, interior_mesh, room_plan
from ...core.errors import bad_args
from .limits_interior import NARROWEST_OPENING, WIDEST_OPENING

SHELL_PROPERTY = "blendworks_room_shell"
OPENING_KINDS = ("window", "door", "opening")
CUTTER_MARGIN = 0.05
FACE_PROBE = 0.01


def opening_defaults(kind):
    if kind == "door":
        return building_standards.value("door_width"), building_standards.value("door_height"), 0.0
    if kind == "window":
        return building_standards.value("window_width"), building_standards.value("window_height"), building_standards.value("window_sill")
    return building_standards.value("door_width"), building_standards.value("door_height"), 0.0


def nearest_wall(layout, point, room=None):
    """The wall segment whose centre line passes nearest the point: the room, the edge, the distance along it."""
    best = None
    for name, entry in layout.items():
        if room is not None and name != room:
            continue
        for index, (a, b) in enumerate(room_plan.wall_segments(entry["plan"])):
            (ux, uy), length = room_plan.direction(a, b)
            along = (point[0] - a[0]) * ux + (point[1] - a[1]) * uy
            off = abs(-(point[0] - a[0]) * uy + (point[1] - a[1]) * ux)
            gap = off + max(0.0, -along, along - length)
            if best is None or gap < best[0] - 1e-9:
                best = (gap, name, index, along, length)
    if best is None:
        raise bad_args(f"no room named {room}")
    return best


def place_opening(layout, spec, height):
    width_default, height_default, sill_default = opening_defaults(spec["kind"])
    width = spec.get("width", width_default)
    if not NARROWEST_OPENING <= width <= WIDEST_OPENING:
        raise bad_args(f"opening {spec['name']}: width {width} m is outside {NARROWEST_OPENING.plain()} to {WIDEST_OPENING.plain()} m (limits {NARROWEST_OPENING.key}, {WIDEST_OPENING.key})")
    tall = spec.get("height", height_default)
    sill = spec.get("sill", sill_default)
    gap, room, index, along, length = nearest_wall(layout, spec["at"], spec.get("room"))
    entry = layout[room]
    if gap > max(entry["thickness"][index], 0.05):
        raise bad_args(f"opening {spec['name']}: {spec['at']} is {gap:.3f} m from the nearest wall of {room}")
    if along - width / 2.0 < -1e-6 or along + width / 2.0 > length + 1e-6:
        raise bad_args(f"opening {spec['name']}: {width} m wide does not fit the {length:.3f} m wall at {spec['at']}")
    if sill + tall > height + 1e-6:
        raise bad_args(f"opening {spec['name']}: sill {sill} m plus height {tall} m reach above the {height} m ceiling")
    a, b = room_plan.wall_segments(entry["plan"])[index]
    (ux, uy), _ = room_plan.direction(a, b)
    centre = [a[0] + ux * along, a[1] + uy * along]
    neighbour = entry["neighbours"][index]
    return {
        "name": spec["name"], "kind": spec["kind"], "room": room, "neighbour": neighbour, "wall": index,
        "centre": [round(value, 6) for value in centre], "direction": [round(ux, 9), round(uy, 9)],
        "inward": [round(-uy, 9), round(ux, 9)], "width": width, "height": tall, "sill": sill,
        "thickness": entry["thickness"][index], "exterior": neighbour is None,
    }


def wall_solid(ctx, name, layout, height, materials):
    pieces = []
    for index, entry in enumerate(layout.values()):
        builder = interior_mesh.Builder()
        builder.ring(entry["outer"], entry["clear"], 0.0, height)
        pieces.append(builder.to_object(ctx, name if index == 0 else f"{name}_part_{index}"))
    walls = pieces[0]
    interior_mesh.cut(ctx, walls, pieces[1:], "UNION")
    for material in materials:
        walls.data.materials.append(material)
    return walls


def opening_cutter(ctx, name, opening):
    builder = interior_mesh.Builder()
    ux, uy = opening["direction"]
    nx, ny = opening["inward"]
    centre = (opening["centre"][0], opening["centre"][1], opening["sill"] + opening["height"] / 2.0)
    half = (opening["width"] / 2.0, opening["thickness"] / 2.0 + CUTTER_MARGIN, opening["height"] / 2.0)
    bottom = opening["sill"] <= 1e-6
    if bottom:
        half = (half[0], half[1], half[2] + CUTTER_MARGIN / 2.0)
        centre = (centre[0], centre[1], centre[2] - CUTTER_MARGIN / 2.0)
    builder.box(centre, ((ux, uy, 0.0), (nx, ny, 0.0), (0.0, 0.0, 1.0)), half)
    return builder.to_object(ctx, name)


def in_opening(point, opening, margin=1e-4):
    ox, oy = opening["centre"]
    ux, uy = opening["direction"]
    nx, ny = opening["inward"]
    along = (point.x - ox) * ux + (point.y - oy) * uy
    depth = (point.x - ox) * nx + (point.y - oy) * ny
    inside = abs(along) <= opening["width"] / 2.0 + margin and abs(depth) <= opening["thickness"] / 2.0 + margin
    return inside and opening["sill"] - margin <= point.z <= opening["sill"] + opening["height"] + margin, depth


def face_owner(centre, normal, layout, openings, names):
    """Slot of a wall face: the room it faces, the room side of an opening's reveal, or the outside."""
    outside = len(names)
    for opening in openings:
        inside, depth = in_opening(centre, opening)
        if inside:
            if depth >= 0.0:
                return names.index(opening["room"])
            return outside if opening["neighbour"] is None else names.index(opening["neighbour"])
    if abs(normal.z) >= interior_mesh.HORIZONTAL:
        return outside
    probe = (centre.x + normal.x * FACE_PROBE, centre.y + normal.y * FACE_PROBE)
    for index, name in enumerate(names):
        if room_plan.inside(probe, layout[name]["clear_outline"]):
            return index
    return outside


def assign_slots(walls, layout, openings):
    names = list(layout)
    mesh = walls.data
    for polygon in mesh.polygons:
        polygon.material_index = face_owner(polygon.center, polygon.normal, layout, openings, names)
    interior_mesh.metre_uvs(mesh)


def slab(ctx, name, points, z0, z1, material):
    builder = interior_mesh.Builder()
    builder.prism(points, z0, z1)
    obj = builder.to_object(ctx, name, [material])
    interior_mesh.metre_uvs(obj.data)
    return obj


def shell_record(layout, openings, height, args, objects):
    rooms = {}
    for name, entry in layout.items():
        rooms[name] = {
            "plan": [list(point) for point in entry["plan"]],
            "clear": [list(point) for point in entry["clear_outline"]],
            "neighbours": entry["neighbours"],
            "thickness": entry["thickness"],
            "floor": objects[name]["floor"],
            "ceiling": objects[name]["ceiling"],
            "wall_material": objects[name]["wall_material"],
        }
    return {"rooms": rooms, "openings": {opening["name"]: opening for opening in openings}, "height": height,
            "exterior_wall": args["wall_thickness"], "partition_wall": args["partition_thickness"], "slab": args["slab_thickness"]}


def check_names(rooms, openings):
    seen = set()
    for item in list(rooms) + list(openings):
        if item["name"] in seen:
            raise bad_args(f"the name {item['name']} is used twice among rooms and openings")
        seen.add(item["name"])
