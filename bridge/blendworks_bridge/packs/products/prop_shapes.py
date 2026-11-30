"""Mesh builders of prop parts with rounded edges: filleted outlines and profiles, boards, turned parts, bars and lofts."""

import math

from mathutils import Matrix, Vector

from ...core.errors import bad_args
from ..modelling.extrusion import extrusion_data
from ...core.meshdata import MeshData
from ..modelling.outlines import offset_loop, signed_area
from ..modelling.revolve import lathe_data
from ..modelling.skin import newell_normal, planar_uvs, skin
from ..modelling.sweeping import sweep_rings

EDGE_SEGMENTS = 3
ARC_STEP = math.radians(30.0)
RING_STEP = 0.025


def arc_steps(angle, least=1):
    return max(least, int(math.ceil(abs(angle) / ARC_STEP - 1e-4)))


def fillet_corner(previous, corner, following, radius):
    a = Vector(previous) - Vector(corner)
    b = Vector(following) - Vector(corner)
    if a.length < 1e-12 or b.length < 1e-12:
        return [tuple(corner)]
    a.normalize()
    b.normalize()
    cosine = max(-1.0, min(1.0, a.dot(b)))
    opening = math.acos(cosine)
    turn = math.pi - opening
    if turn < 1e-6:
        return [tuple(corner)]
    reach = min(radius / math.tan(opening / 2.0), 0.49 * (Vector(previous) - Vector(corner)).length, 0.49 * (Vector(following) - Vector(corner)).length)
    fitted = reach * math.tan(opening / 2.0)
    start = Vector(corner) + a * reach
    end = Vector(corner) + b * reach
    bisector = (a + b).normalized()
    centre = Vector(corner) + bisector * (fitted / math.sin(opening / 2.0))
    first = start - centre
    second = end - centre
    sweep = math.atan2(first.x * second.y - first.y * second.x, first.dot(second))
    steps = arc_steps(sweep, EDGE_SEGMENTS)
    points = []
    for step in range(steps + 1):
        angle = sweep * step / steps
        rotated = Vector((first.x * math.cos(angle) - first.y * math.sin(angle), first.x * math.sin(angle) + first.y * math.cos(angle)))
        points.append(tuple(centre + rotated))
    return points


def fillet(points, radius, closed=True, keep_ends=True):
    """Rounds every corner of a 2D polyline with an arc of radius (a number, or one per point)."""
    radii = radius if isinstance(radius, (list, tuple)) else [radius] * len(points)
    count = len(points)
    out = []
    for index in range(count):
        if not closed and (index == 0 or index == count - 1):
            out.append(tuple(points[index]))
            continue
        if radii[index] <= 0.0:
            out.append(tuple(points[index]))
            continue
        out.extend(fillet_corner(points[index - 1], points[index], points[(index + 1) % count], radii[index]))
    return out


def rounded_rect(width, depth, radius, centre=(0.0, 0.0)):
    half_w, half_d = width / 2.0, depth / 2.0
    radius = min(radius, 0.999 * min(half_w, half_d))
    cx, cy = centre
    corners = [(cx + half_w, cy + half_d), (cx - half_w, cy + half_d), (cx - half_w, cy - half_d), (cx + half_w, cy - half_d)]
    return fillet(corners, radius)


def circle(radius, segments, centre=(0.0, 0.0)):
    cx, cy = centre
    return [(cx + radius * math.cos(math.tau * k / segments), cy + radius * math.sin(math.tau * k / segments)) for k in range(segments)]


def board(outline, thickness, edge, holes=()):
    """A plate from z 0 up to thickness, every rim rounded by edge with three segments."""
    return extrusion_data(outline, list(holes), thickness, edge, EDGE_SEGMENTS, False)


def densified(points, step, skip_axis=False):
    """Points with extra ones on every segment longer than step, so wear weights and bends have vertices to live on."""
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        on_axis = skip_axis and (abs(a[0]) < 1e-12 or abs(b[0]) < 1e-12)
        pieces = 1 if on_axis else max(1, int(math.ceil(length / step - 1e-9)))
        for piece in range(1, pieces + 1):
            t = piece / pieces
            out.append(tuple(a[k] + (b[k] - a[k]) * t for k in range(len(a))))
    return out


def turned(profile, segments, step=RING_STEP):
    """A part turned about z from an [r, z] profile that starts and ends on the axis."""
    return lathe_data(densified(profile, step, skip_axis=True), "z", segments, 360.0, True, True, False)


def ring_basis(ring, direction):
    centre = sum(ring, Vector()) / len(ring)
    axis = direction.normalized()
    first = ring[0] - centre
    first = (first - axis * first.dot(axis))
    if first.length < 1e-12:
        first = axis.orthogonal()
    first.normalize()
    return centre, first, axis.cross(first)


def eased_rings(ring, direction, radius, steps=EDGE_SEGMENTS):
    """Rings that round off the end of a section: inset by radius (1 - cos) while moving radius sin outward."""
    centre, first, second = ring_basis(ring, direction)
    flat = [((point - centre).dot(first), (point - centre).dot(second)) for point in ring]
    reverse = signed_area(flat) < 0
    ordered = list(reversed(flat)) if reverse else flat
    axis = direction.normalized()
    rings = []
    for step in range(1, steps + 1):
        angle = math.pi / 2.0 * step / steps
        moved = offset_loop(ordered, radius * (1.0 - math.cos(angle)))
        if reverse:
            moved = list(reversed(moved))
        shortest = min(math.dist(moved[index], moved[index - 1]) for index in range(len(moved)))
        if signed_area(moved) * signed_area(flat) <= 0 or shortest < 1e-7:
            raise bad_args("the end rounding is as large as the section's corners; round the corners more or the end less")
        advance = axis * (radius * math.sin(angle))
        rings.append([centre + first * u + second * v + advance for u, v in moved])
    return rings


def closed_tube(rings):
    """Skins rings into a tube and closes both ends with faces wound like the skin, so the solid is consistent whatever the rings' turn."""
    data = MeshData()
    indices = skin(data, rings)
    for ring_indices, points, reverse in ((indices[0], rings[0], True), (indices[-1], rings[-1], False)):
        order = list(reversed(range(len(points)))) if reverse else list(range(len(points)))
        ordered = [points[i] for i in order]
        normal = newell_normal(ordered)
        if normal.length < 1e-15:
            raise bad_args("a tube end has no area")
        data.face([ring_indices[i] for i in order], planar_uvs(ordered, normal.normalized()), data.island_count(), 0, False)
    return data


def skinned(rings, start, end, start_direction, end_direction, steps=EDGE_SEGMENTS):
    """Skins rings into a closed solid; start and end are an easing radius or 0 for a flat cap, rounded in steps."""
    if start > 0.0:
        rings = list(reversed(eased_rings(rings[0], start_direction, start, steps))) + rings
    if end > 0.0:
        rings = rings + eased_rings(rings[-1], end_direction, end, steps)
    return closed_tube(rings)


def bar(points, profile, up=(0.0, 0.0, 1.0), start=0.0, end=0.0, scale_start=1.0, scale_end=1.0, level_start=False):
    """A bar along a path with a 2D profile; start and end round the ends off by that radius inside the path's length.
    level_start saws the start square to the floor instead of across the bar, as a raked leg's foot is cut to stand flat."""
    path = [Vector(point) for point in densified([tuple(point) for point in points], RING_STEP)]
    floor = path[0].z
    if start > 0.0:
        path[0] = path[0] + (path[1] - path[0]).normalized() * start
    if end > 0.0:
        path[-1] = path[-1] + (path[-2] - path[-1]).normalized() * end
    rings, _ = sweep_rings(path, False, profile, Vector(up), 0.0, scale_start, scale_end)
    start_direction = path[0] - path[1]
    if level_start:
        along = (path[1] - path[0]).normalized()
        level = floor + start
        rings[0] = [point + along * ((level - point.z) / along.z) for point in rings[0]]
        start_direction = Vector((0.0, 0.0, -1.0))
    return skinned(rings, start, end, start_direction, path[-1] - path[-2])


def lofted(sections, start=0.0, end=0.0, step=None, steps=EDGE_SEGMENTS):
    """Skins planar 3D sections given as lists of Vectors with the same point count; step adds rings between sections
    further apart than it, so wear weights and shading have vertices along the length."""
    rings = [[Vector(point) for point in ring] for ring in sections]
    if step is not None:
        dense = [rings[0]]
        for first, second in zip(rings, rings[1:]):
            gap = ((sum(second, Vector()) - sum(first, Vector())) / len(first)).length
            pieces = max(1, int(math.ceil(gap / step - 1e-9)))
            dense += [[a.lerp(b, piece / pieces) for a, b in zip(first, second)] for piece in range(1, pieces + 1)]
        rings = dense
    first = sum(rings[0], Vector()) / len(rings[0])
    second = sum(rings[1], Vector()) / len(rings[1])
    last = sum(rings[-1], Vector()) / len(rings[-1])
    before = sum(rings[-2], Vector()) / len(rings[-2])
    return skinned(rings, start, end, first - second, last - before, steps)


def placed(data, location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0)):
    matrix = Matrix.Translation(Vector(location)) @ Matrix.Rotation(rotation[2], 4, "Z") @ Matrix.Rotation(rotation[1], 4, "Y") @ Matrix.Rotation(rotation[0], 4, "X")
    return data.transform(matrix)


def aligned(data, start, end):
    """Moves data built along +z from z 0 so that its axis runs from start to end."""
    a, b = Vector(start), Vector(end)
    direction = b - a
    rotation = Vector((0.0, 0.0, 1.0)).rotation_difference(direction.normalized()).to_matrix().to_4x4()
    return data.transform(Matrix.Translation(a) @ rotation)


def merged(*parts):
    data = MeshData()
    for part in parts:
        data.append(part)
    return data


def superellipse(a, b, exponent, segments, centre=(0.0, 0.0, 0.0), axes=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0))):
    """A closed section of half-sizes a and b in the plane of axes: an ellipse at exponent 2, a rounded rectangle as it grows."""
    origin, first, second = Vector(centre), Vector(axes[0]), Vector(axes[1])
    points = []
    for index in range(segments):
        angle = math.tau * index / segments
        c, s = math.cos(angle), math.sin(angle)
        u = a * math.copysign(abs(c) ** (2.0 / exponent), c)
        v = b * math.copysign(abs(s) ** (2.0 / exponent), s)
        points.append(origin + first * u + second * v)
    return points


def polar_section(radius_at, segments, z):
    """A closed section at height z whose radius at each angle is radius_at(angle)."""
    return [Vector((radius_at(math.tau * k / segments) * math.cos(math.tau * k / segments), radius_at(math.tau * k / segments) * math.sin(math.tau * k / segments), z))
            for k in range(segments)]


def turned_ring(profile, segments, step=RING_STEP):
    """A ring turned about z from a closed [r, z] profile that stays off the axis, such as a ferrule."""
    return lathe_data(densified(list(profile) + [profile[0]], step)[:-1], "z", segments, 360.0, False, True, True)


def volume(data):
    """Enclosed volume of a closed mesh, from the signed tetrahedra of its faces' fans."""
    total = 0.0
    for face in data.faces:
        first = data.verts[face[0]]
        for b, c in zip(face[1:-1], face[2:]):
            total += first.dot(data.verts[b].cross(data.verts[c]))
    return abs(total) / 6.0


EDGE_PROFILES = ("eased", "thumbnail", "bevelled")


def edge_profile(kind, thickness, edge, undercut):
    """The side of a slab from its bottom face to its top face as (inset, z) levels: eased arrises, a thumbnail
    moulding rounded over the top, or a bevel under the edge that makes a thick top look light."""
    run = 0.05
    if kind == "thumbnail":
        points, radii = [(run, 0.0), (0.0, 0.0), (0.0, thickness), (run, thickness)], [0.0, edge, 0.46 * thickness, 0.0]
    elif kind == "bevelled":
        points = [(undercut + run, 0.0), (undercut, 0.0), (0.0, thickness * 0.55), (0.0, thickness), (run, thickness)]
        radii = [0.0, edge, 0.006, edge, 0.0]
    else:
        points, radii = [(run, 0.0), (0.0, 0.0), (0.0, thickness), (run, thickness)], [0.0, edge, edge, 0.0]
    return fillet(points, radii, closed=False)[1:-1]


def profiled_slab(corners, corner_radii, levels, least):
    """A slab over a convex outline whose side follows (inset, z) levels; each level's corners round by the outline's
    radius less the inset, never below least."""
    rings = []
    for inset, z in levels:
        loop = fillet(offset_loop(corners, inset), [max(radius - inset, least) for radius in corner_radii])
        rings.append([Vector((x, y, z)) for x, y in loop])
    return closed_tube(rings)
