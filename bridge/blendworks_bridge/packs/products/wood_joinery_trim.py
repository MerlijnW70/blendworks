import bmesh
import numpy
from mathutils import Vector

from ..modelling.refusals import CONSTRAINT, GEOMETRY, refusal
from .wood_joinery import cut, entry_and_exit
from .wood_joinery_shapes import beyond, block, clean_cut, end_axis, make, move_end, near_copy, orthonormal, spans, world_points

INSET = 0.006
SLACK = 0.003
FLOOR_TOLERANCE = 0.0002
SCRIBE_INSIDE = 0.004
FIT_SOURCE = "a part is cut to fit by scribing its end to the face it meets and sawing to the line, so its shoulders follow that face at any angle (Joyce, The Technique of Furniture Making, 1970)"


def section_at(part, point, normal):
    bm = bmesh.new()
    try:
        bm.from_mesh(part.data)
        bm.transform(part.matrix_world)
        made = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=point, plane_no=normal)
        return [vert.co.copy() for vert in made["geom_cut"] if isinstance(vert, bmesh.types.BMVert)]
    finally:
        bm.free()


def extend(ctx, part, end_point, direction, reach):
    axis = Vector(direction).normalized()
    plane = Vector(end_point) - axis * INSET
    if len(section_at(part, plane, axis)) < 3:
        raise refusal(GEOMETRY, f"{part.name} has no closed section {INSET * 1000:.0f} mm from its end to extend", at="member", got=None,
                      required="a solid end on the member's axis", hint=f"check that {part.name}'s axis runs inside it")
    points = world_points(part)
    beyond_plane = (points - numpy.asarray(plane)) @ numpy.asarray(axis) > 0.0
    points[beyond_plane] += numpy.asarray(axis) * reach
    inverse = numpy.array(part.matrix_world.inverted())
    part.data.vertices.foreach_set("co", (points @ inverse[:3, :3].T + inverse[:3, 3]).ravel())
    part.data.update()


def end_reach(part, end_point, axis):
    _, side, other = orthonormal(axis)
    found = spans([part], end_point, [side, other], end_point, 0.08)
    if found is None:
        return 0.03
    return float(numpy.hypot(max(abs(found[0][0]), abs(found[0][1])), max(abs(found[1][0]), abs(found[1][1]))))


def scribe_to(ctx, hosts, part, mouth, axis, reach, inside):
    _, side, other = orthonormal(axis)
    zone = block(mouth - axis * (reach * 2.0 + SLACK), (side, other, axis), ((-reach * 2.0, reach * 2.0), (-reach * 2.0, reach * 2.0), (0.0, reach * 2.0 + 2.0 * SLACK + inside)))
    name = near_copy(ctx, hosts, f"{part.name}__scribe", zone)
    far = make(ctx, f"{part.name}__far", beyond(mouth + axis * inside, axis))
    if name is not None:
        cut(ctx, far.name, name, operation="union", keep=False)
    clean_cut(ctx, part.name, far.name, keep=False)


def plane_trim(ctx, part, point, normal):
    make(ctx, f"{part.name}__saw", beyond(point, normal))
    clean_cut(ctx, part.name, f"{part.name}__saw", keep=False)


def place(host, member, end):
    try:
        axis, hits = entry_and_exit(host, member, end)
    except ValueError as error:
        raise refusal(GEOMETRY, str(error), at="member", got=None, required=f"{member.name}'s {end} aimed at {host.name}",
                      hint=f"move {member.name} so its axis runs into {host.name}") from error
    mouth, normal = hits[0]
    exit_point, exit_normal = hits[1] if len(hits) > 1 else (None, None)
    return {"axis": axis, "mouth": mouth, "normal": normal, "exit": exit_point, "exit_normal": exit_normal,
            "thickness": (exit_point - mouth).length if exit_point is not None else None}


def fit_end(ctx, host, member, end, depth=0.0, bottom=None):
    spot = place(host, member, end)
    axis, mouth = spot["axis"], spot["mouth"]
    end_point, _ = end_axis(member, end)
    reach = end_reach(member, end_point, axis)
    if spot["thickness"] is not None and depth > spot["thickness"] + 1e-6:
        raise refusal(CONSTRAINT, f"{member.name} cannot end {depth * 1000:.1f} mm into {host.name}, which is {spot['thickness'] * 1000:.1f} mm thick there",
                      at="depth", got={"depth_mm": round(depth * 1000.0, 1)}, required=f"at most {spot['thickness'] * 1000:.1f} mm", hint="give a smaller depth")
    short = max(0.0, (mouth - end_point).dot(axis))
    extend(ctx, member, end_point, axis, short + depth + reach + SLACK)
    if depth <= 0.0 and bottom is None:
        scribe_to(ctx, [host], member, mouth, axis, reach, min(SCRIBE_INSIDE, (spot["thickness"] or SCRIBE_INSIDE * 2.0) / 2.0))
        new_end = mouth
    else:
        point, normal = bottom if bottom is not None else (mouth - spot["normal"] * depth, -spot["normal"])
        plane_trim(ctx, member, point, normal)
        new_end = mouth + axis * ((point - mouth).dot(normal) / max(axis.dot(normal), 1e-6))
    move_end(member, end, new_end)
    spot.update({"reach": reach, "moved": round(float((new_end - end_point).dot(axis)), 5)})
    return spot


def floor_end(part, floor):
    ends = [end_axis(part, end) + (end,) for end in ("start", "end")]
    return min(ends, key=lambda item: item[0].z)


def level(ctx, part, floor):
    low = float(world_points(part)[:, 2].min())
    point, direction, end = floor_end(part, floor)
    if low > floor + FLOOR_TOLERANCE:
        if direction.z > -0.2:
            raise refusal(GEOMETRY, f"{part.name} stands {(low - floor) * 1000:.1f} mm above the floor and its end does not point down to it", at="names",
                          got={"rise_mm": round((low - floor) * 1000.0, 1)}, required="a part whose lower end points at the floor", hint=f"move {part.name} down to the floor")
        reach = end_reach(part, point, direction)
        extend(ctx, part, point, direction, (low - floor) / -direction.z + reach + SLACK)
    plane_trim(ctx, part, Vector((point.x, point.y, floor)), Vector((0.0, 0.0, -1.0)))
    if abs(direction.z) > 1e-6:
        move_end(part, end, point + direction * ((floor - point.z) / direction.z))
    return {"name": part.name, "foot_area": round(foot_area(part, floor), 6), "moved": round(low - floor, 5)}


def foot_area(part, floor):
    matrix = part.matrix_world
    total = 0.0
    for polygon in part.data.polygons:
        heights = [(matrix @ part.data.vertices[index].co).z for index in polygon.vertices]
        if max(heights) <= floor + FLOOR_TOLERANCE:
            total += polygon.area
    return total