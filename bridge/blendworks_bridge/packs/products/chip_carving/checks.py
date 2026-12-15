import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ....core.errors import bad_args
from ..carving_common.joints import JOINT_CLEARANCE, Region, too_near
from ..carving_common.openings import through_openings, to_local, too_close
from ..tracery.limits import LEAST_BAR
from .chips import wall_triangles
from .plane2d import bounds, boxes_meet, crossing, edges_of, inside, overlap, segment_distance

MARGIN = 1e-5
SINK = 1e-6
PROBE = 1e-4
LEAST_STEP = 1e-7


def named(element, kind):
    return f"elements[{element}] ({kind})"


def check_outline(made, face, label, part):
    outline = made["outline"]
    outer, holes = face.outer_around(outline[0]), face.holes()
    past = any(not inside(point, outer) or gap(point, outer) < MARGIN for point in outline)
    if past or any(crossing(a, b, c, d) for a, b in edges_of(outline) for c, d in edges_of(outer)):
        raise bad_args(f"{label} runs past the outline of the {face.name} face of {part}; keep every chip inside its flat face")
    for hole in holes:
        if any(inside(point, hole) for point in outline) or any(inside(point, outline) for point in hole) or \
                any(crossing(a, b, c, d) for a, b in edges_of(outline) for c, d in edges_of(hole)) or any(gap(point, hole) < MARGIN for point in outline):
            raise bad_args(f"{label} reaches a socket, mortise or tenon cut into the {face.name} face of {part}, or carving already there; move it clear of them")


def gap(point, loop):
    return min(segment_distance(point, loop[index - 1], corner) for index, corner in enumerate(loop))


def check_overlaps(chips, kinds):
    boxes = [bounds(chip["outline"], MARGIN) for chip in chips]
    order = sorted(range(len(chips)), key=lambda index: boxes[index][0])
    for position, first in enumerate(order):
        for second in order[position + 1:]:
            if boxes[second][0] > boxes[first][2]:
                break
            if boxes_meet(boxes[first], boxes[second]) and overlap(chips[first]["outline"], chips[second]["outline"]):
                one, other = sorted((chips[first]["element"], chips[second]["element"]))
                raise bad_args(f"{named(one, kinds[one])} and {named(other, kinds[other])} overlap: a carver cannot cut one chip into another")


def thickness_at(tree, face, point):
    downward = Vector(-face.normal)
    origin = Vector(face.lift(point) + face.normal * PROBE)
    entry, through = None, 0.0
    hit = tree.ray_cast(origin, downward)
    while hit[0] is not None:
        entry = hit[0] if entry is None else entry
        if downward.dot(hit[1]) > 0.0:
            through = (hit[0] - entry).length
        hit = tree.ray_cast(hit[0] + downward * LEAST_STEP, downward)
    return through


def check_depth(made, face, tree, share, label, part):
    thickness = thickness_at(tree, face, made["deepest"])
    if made["depth"] > share * thickness:
        raise bad_args(f"{label} cuts {made['depth'] * 1000:.1f} mm deep, more than {share * 100:.0f}% of the {thickness * 1000:.1f} mm of wood under it in {part}; "
                       f"make its chips smaller or the knife angle flatter")


def check_sockets(made_chips, labels, face, bm, part):
    flat = set(face.faces)
    others = [polygon for polygon in bm.faces if polygon not in flat]
    verts = [vert.co.copy() for vert in bm.verts]
    tree = BVHTree.FromPolygons(verts, [[vert.index for vert in polygon.verts] for polygon in others], all_triangles=False)
    points, triangles, owners = [], [], []
    for index, made in enumerate(made_chips):
        for wall in sunk_walls(made, face):
            triangles.append([len(points), len(points) + 1, len(points) + 2])
            points += [Vector(point) for point in wall]
            owners.append(index)
    walls = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    hits = walls.overlap(tree)
    if hits:
        first = min(owners[pair[0]] for pair in hits)
        raise bad_args(f"{labels[first]} reaches a socket, mortise or tenon of {part}, or another face; move it clear of the joint")


def sunk_walls(made, face):
    sunk = []
    for wall in wall_triangles(made):
        centre = sum(wall) / 3.0
        sunk.append([point + (centre - point) * SINK * 10.0 - face.normal * SINK for point in wall])
    return sunk


def check_openings(made_chips, labels, part, face):
    board, openings = through_openings(part)
    plans = [[face.flat(point) for point in to_local(board, opening)] for opening in openings]
    for made, label in zip(made_chips, labels):
        near = too_close(made["outline"], plans, float(LEAST_BAR))
        if near is not None:
            raise bad_args(f"{label} comes within {near[1] * 1000:.1f} mm of a pierced opening in {part.name}; leave a bar of at least {float(LEAST_BAR) * 1000:.1f} mm")


def face_frame(face):
    normal = numpy.asarray(face.normal, dtype=float)
    along = face.u - normal * float(face.u @ normal)
    along = along / numpy.linalg.norm(along)
    axes = numpy.array([along, numpy.cross(normal, along), normal])
    return face.origin + normal * (face.offset - float(normal @ face.origin)), axes


def check_joints(made_chips, labels, face, part):
    origin, axes = face_frame(face)
    regions, names = [], []
    for element in sorted({made["element"] for made in made_chips}):
        own = [made for made in made_chips if made["element"] == element]
        points = numpy.array([point for made in own for point in list(made["rim"]) + list(made["inner"])], dtype=float)
        local = (points - origin) @ axes.T
        regions.append(Region(origin, axes, local[:, :2], float(local[:, 2].min()), float(local[:, 2].max())))
        names.append(labels[made_chips.index(own[0])])
    near = too_near(part, regions)
    if near is not None:
        index, what, width = near
        raise bad_args(f"{names[index]} reaches a socket, mortise or tenon of {part.name}: it comes within {width * 1000:.1f} mm of {what}; "
                       f"keep it {JOINT_CLEARANCE * 1000:.0f} mm clear of it")
