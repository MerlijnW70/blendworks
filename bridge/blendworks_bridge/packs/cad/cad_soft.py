import bpy
import numpy
from mathutils import Vector

from ..textiles import fabric_data
from ..textiles.cloth_contact import Carried, push_out
from ..textiles.cloth_items import PIPING_RADIUS, PRESSURE_STEP
from ..textiles.cloth_mesh import pillow
from ..textiles.cloth_run import make_object, report, settle
from ..textiles.cloth_solver import CONTACT_GAP, HEM_LAYERS
from .cad_scene import CONNECTIONS_PROPERTY, MATERIAL_PROPERTY, PART_PROPERTY, ROOT_PROPERTY, connections_of

CARRIED_PROPERTIES = (PART_PROPERTY, "part", MATERIAL_PROPERTY, CONNECTIONS_PROPERTY, "wood_joints")
SEWN_KINDS = ("stitch", "glue", "snap")
ATTACH_REACH = 0.05
PATCH_SHARE = 0.25
FOLLOW_VERTICES = 6
CONTENTS_PRESSURE = 40.0
SEWN_SOURCE = ("a soft part is sewn as two panels joined round their edge, cut larger than the solid by its depth so the sewn cover reaches the "
               "solid's thickness when filled (a parabolic dome of rise h over span w is w + 8h^2 / 3w long); a cover sewn onto a part lies flat and held on that side; pressure stands for the contents, gravity and the solids around it shape it; hardware sewn only to the cover rides on its nearest cloth vertices; where solids inside rest closer to the ground than the cloth is thick, the ground gives way under the cloth by that layer, "
               "as a floor covering does")


class Floor(Carried):
    def __init__(self, height):
        self.height = float(height)

    def resolve(self, points, previous, thickness, friction):
        depth = self.height + thickness - points[:, 2]
        push_out(points, previous, depth > 0.0, depth, numpy.array([0.0, 0.0, 1.0]), friction, self.carried(len(points)))


def build_of(obj):
    root = obj.parent
    if obj.type != "MESH" or obj.get(MATERIAL_PROPERTY) is None or root is None or root.get(ROOT_PROPERTY) is None:
        return None
    return root


def world_points(obj):
    local = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", local)
    matrix = numpy.array(obj.matrix_world)
    points = local.reshape(-1, 3)
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def frame_of(points):
    low, high = points.min(axis=0), points.max(axis=0)
    size = high - low
    order = numpy.argsort(size)
    thin, across, along = order[0], order[1], order[2]
    basis = numpy.zeros((3, 3))
    basis[0, across] = 1.0
    basis[1, along] = 1.0
    basis[2, thin] = 1.0
    if numpy.linalg.det(basis) < 0.0:
        basis[0, across] = -1.0
    return (low + high) / 2.0, size[across], size[along], size[thin], basis


def ground_of(root):
    lowest = [world_points(child)[:, 2].min() for child in root.children_recursive if child.type == "MESH"]
    return float(min(lowest)) if lowest else 0.0


def floor_under(root, colliders, frame, mechanics):
    centre, width, length, _, basis = frame
    layer = mechanics["thickness"] * max(1.0, mechanics.get("hem_layers", HEM_LAYERS)) + 2.0 * CONTACT_GAP
    floor = ground_of(root)
    for child in root.children_recursive:
        if child.name in colliders and child.type == "MESH":
            near = in_footprint(world_points(child), centre, width, length, basis)
            if len(near):
                floor = min(floor, float(near[:, 2].min()) - layer)
    return floor


def colliders_of(root, sewn):
    return [child.name for child in root.children_recursive if child.type == "MESH" and child.name not in sewn]


def remove_part(obj):
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if mesh.users == 0:
        bpy.data.meshes.remove(mesh)


def carry(old, new, root):
    for key in CARRIED_PROPERTIES:
        if old.get(key) is not None:
            new[key] = old[key]
    new.parent = root
    new.matrix_parent_inverse = root.matrix_world.inverted()
    for material in old.data.materials:
        if material is not None and material.name not in [slot.name for slot in new.data.materials if slot is not None]:
            new.data.materials.append(material)
    name = old.name
    remove_part(old)
    new.name = name
    new.data.name = name


def arc_length(span, rise):
    return span + 8.0 * rise * rise / (3.0 * span)


def outside_partners(parts, root):
    names = {part.name for part in parts}
    partners = set()
    for part in parts:
        partners.update(entry["other"] for entry in connections_of(part) if entry["other"] not in names and entry["kind"] in SEWN_KINDS)
    return [child for child in root.children_recursive if child.name in partners]


def in_footprint(points, centre, width, length, basis):
    across = numpy.abs((points - centre) @ basis[0]) <= 0.5 * width
    along = numpy.abs((points - centre) @ basis[1]) <= 0.5 * length
    return points[across & along]


def attached_face(parts, root, frame):
    centre, width, length, depth, basis = frame
    if depth > PATCH_SHARE * min(width, length):
        return 0.0, None
    for partner in outside_partners(parts, root):
        near = in_footprint(world_points(partner), centre, width, length, basis)
        if not len(near):
            continue
        offsets = (near - centre) @ basis[2]
        side = 1.0 if offsets.mean() > 0.0 else -1.0
        face = float(offsets.min() if side > 0.0 else offsets.max())
        if face * side >= -(0.5 * depth + ATTACH_REACH):
            return side, face
    return 0.0, None


def sewn_start(pattern, rise, side):
    count = len(pattern.rest)
    start = pattern.start.copy()
    if side == 0.0:
        return start, None
    dome = start[:count, 2] / (0.5 * rise)
    start[:count, 2] = -0.5 * rise + rise * dome
    start[count:, 2] = -0.5 * rise
    return start, pattern.groups["seam"]


def oriented(basis, side):
    if side == 0.0:
        return basis
    turned = basis.copy()
    turned[2] = -side * basis[2]
    if numpy.linalg.det(turned) < 0.0:
        turned[0] = -turned[0]
    return turned


def followers(parts, root):
    held = {part.name for part in parts}
    found = []
    changed = True
    while changed:
        changed = False
        for child in root.children_recursive:
            if child.name in held or child.type != "MESH":
                continue
            links = [entry for entry in connections_of(child) if entry["kind"] != "rest"]
            if links and all(entry["other"] in held for entry in links):
                held.add(child.name)
                found.append(child)
                changed = True
    return found


def follow(parts_following, start, settled):
    moved = {}
    for part in parts_following:
        points = world_points(part)
        gaps = numpy.linalg.norm(start[:, None, :] - points[None, ::max(1, len(points) // 64), :], axis=2).min(axis=1)
        nearest = numpy.argsort(gaps)[:FOLLOW_VERTICES]
        shift = (settled[nearest] - start[nearest]).mean(axis=0)
        part.matrix_world.translation += Vector(shift.tolist())
        moved[part.name] = [round(float(value), 4) for value in shift]
    return moved


def soften(ctx, parts, args):
    obj = parts[0]
    root = build_of(obj)
    frame = frame_of(numpy.concatenate([world_points(part) for part in parts]))
    centre, width, length, depth, basis = frame
    side, face = attached_face(parts, root, frame)
    if side == 0.0:
        rise, extra, origin = depth, 2.0 * (arc_length(width, 0.5 * depth) - width), centre
        extra_length = 2.0 * (arc_length(length, 0.5 * depth) - length)
    else:
        rise = depth
        extra, extra_length = arc_length(width, rise) - width, arc_length(length, rise) - length
        origin = centre + (face - side * 0.5 * rise) * basis[2]
    pattern = pillow(width + extra, length + extra_length, args["spacing"], rise)
    start, pinned = sewn_start(pattern, rise, side)
    points = start @ oriented(basis, side) + origin
    pins = None if pinned is None else {int(index): points[index].copy() for index in pinned}
    mechanics = fabric_data.mechanics(args["fabric"])
    colliders = colliders_of(root, {part.name for part in parts})
    run, cloth, meshes = settle(ctx, pattern, mechanics, points, dict(args, colliders=colliders), pins=pins,
                                extra=[Floor(floor_under(root, set(colliders), frame, mechanics))], closed=True, pressure=args["pressure"], step=PRESSURE_STEP)
    cloth.cord = PIPING_RADIUS
    riding = follow(followers(parts, root), points, run.points)
    new = make_object(ctx, f"{obj.name}_sewn", run, cloth)
    found = report(new, run, cloth, meshes, args["fabric"])
    sewn_from = [part.name for part in parts]
    for part in parts[1:]:
        remove_part(part)
    carry(obj, new, root)
    new["cad_soft"] = args["fabric"]
    new["cad_sewn_from"] = ";".join(sewn_from)
    ctx.view_layer.update()
    return dict(found, name=new.name, panels_m=[round(float(value), 4) for value in pattern.rest.max(axis=0) - pattern.rest.min(axis=0)], sewn_from=sewn_from, followed=riding,
                attached=bool(side != 0.0), source=SEWN_SOURCE)


DEFAULT_PRESSURE = CONTENTS_PRESSURE
