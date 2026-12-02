"""The abrade command: wears the edges and corners of a closed mesh into a rounded, worn form."""

import bmesh
import numpy
from mathutils import Vector

from ....core import kit_limits
from .. import rock_breaks, rock_exposure, rock_rounding, rock_uv
from ...materials import rock_lithology
from ..abrasion import vertex_normals
from ..abrasion import EDGE_DIVISOR, MAX_VOLUME_LOSS, abrade_points, convexity_of, edge_table, mesh_triangles, refine
from ....core.errors import bad_args
from ..fragments import require_convex, solid_from_object
from ..rock_fresh import FRESH_FLAG, rock_params
from ...materials.rock_relief import is_rock_material
from ....core.meshdata import MeshData
from ....core.registry import command
from ....core.limits import FRACTION, LEAST_CONVEXITY, MAX_SEED
from ....core.schema import EXISTS, boolean, integer, length, number, ref, string
from ....core.topology import describe_problems, manifold_report
from ....core.util import get_mesh_object, mesh_counts, rounded

DEFAULT_AMOUNT = 0.5
SHARP_ANGLE = 35.0


def require_closed(mesh, name):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        report = manifold_report(bm)
    finally:
        bm.free()
    if not report["manifold"]:
        raise bad_args(f"{name} is not a closed solid: {describe_problems(report)}")


def write_back(mesh, local, triangles, uvs, materials, smooth):
    data = MeshData()
    data.verts = [Vector(point) for point in local]
    for number, face in enumerate(triangles.tolist()):
        data.face(face, uvs[number], 0, int(materials[number]), bool(smooth[number]))
    data.to_mesh(mesh, mesh.uv_layers.active.name if mesh.uv_layers.active is not None else "UVMap")
    mesh.update()


def to_local(obj, points):
    inverse = numpy.linalg.inv(numpy.array(obj.matrix_world, dtype=numpy.float64))
    return points @ inverse[:3, :3].T + inverse[:3, 3]


def weather(ctx, obj, args):
    """Round every edge and corner of a convex solid to the radius (rock_rounding), keeping its faces planar and each face's
    material on it and on the rounded edges nearest it, then refine to edge_length."""
    ctx.view_layer.update()
    solid = solid_from_object(obj, ctx.depsgraph())
    require_convex(solid, obj.name)
    extent = float(numpy.ptp(solid.used_points(), axis=0).max())
    edge = args.get("edge_length", extent / EDGE_DIVISOR)
    points, triangles, labels, flat, radius = rock_rounding.rounded(solid, args["radius"], edge)
    corners = points[triangles]
    areas = numpy.linalg.norm(numpy.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    flat_share = float(areas[flat].sum() / areas.sum())
    materials = numpy.array(solid.materials, dtype=numpy.int64)[labels]
    smooth = numpy.ones(len(triangles), dtype=bool)
    points, triangles, uvs, materials, smooth = refine(points, triangles, None, materials, smooth, edge)
    fresh = fresh_slots(obj.data)[numpy.minimum(numpy.asarray(materials), len(obj.data.materials) - 1)] if len(obj.data.materials) else numpy.zeros(len(triangles), dtype=bool)
    if args["exposure"]:
        on_fresh = numpy.zeros(len(points), dtype=bool)
        on_fresh[triangles[fresh].ravel()] = True
        share = rock_exposure.shares(points, solid.used_points(), radius, on_fresh, args["seed"])
        points = rock_exposure.sharpened(points, vertex_normals(points, triangles), triangles, solid, share, radius)
    write_back(obj.data, to_local(obj, points), triangles, uvs, materials, smooth)
    if args["exposure"]:
        broken(obj, fresh, args["seed"], edge)
    obj.data.set_sharp_from_angle(angle=numpy.radians(SHARP_ANGLE))
    return {"name": obj.name, "radius": rounded(radius, 6), "asked_radius": args["radius"], "flat_share": rounded(flat_share, 4),
            "volume_loss": rounded(1.0 - abs(volume_of(obj)) / solid.volume(), 6), "mesh": mesh_counts(obj.data)}


def fresh_slots(mesh):
    return numpy.array([material is not None and bool(material.get(FRESH_FLAG)) for material in mesh.materials])


def broken(obj, fresh, seed, edge):
    """Make the fresh break faces hackly and hollow them by the rock's break_hollow share (rock_breaks)."""
    mesh = obj.data
    if not fresh.any():
        return
    material = next((item for item in mesh.materials if item is not None and item.get(FRESH_FLAG)), None)
    hollow = rock_lithology.lithology(rock_params(material).get("lithology", "granite"))["break_hollow"] if is_rock_material(material) else 0.0
    count = len(mesh.vertices)
    flat = numpy.empty(count * 3)
    mesh.vertices.foreach_get("co", flat)
    slots = numpy.zeros(len(mesh.polygons), dtype=numpy.int64)
    mesh.polygons.foreach_get("material_index", slots)
    moved = rock_breaks.rough_breaks(flat.reshape(-1, 3), mesh, fresh_slots(mesh)[slots], hollow, seed, edge)
    mesh.vertices.foreach_set("co", moved.ravel())
    mesh.update()


def volume_of(obj):
    local, triangles, _, _, _ = mesh_triangles(obj.data)
    matrix = numpy.array(obj.matrix_world, dtype=numpy.float64)
    world = local @ matrix[:3, :3].T + matrix[:3, 3]
    a, b, c = world[triangles[:, 0]], world[triangles[:, 1]], world[triangles[:, 2]]
    return float(numpy.einsum("ij,ij->i", a, numpy.cross(b, c)).sum()) / 6.0


def unwrapped(ctx, obj, args, result):
    if args["unwrap"]:
        result["uv_coverage"] = rounded(rock_uv.unwrap(ctx.view_layer, obj), 4)
    return result


@command(
    "abrade",
    f"Round edges by abrasion (curvature-weighted, at most {int(MAX_VOLUME_LOSS * 100)} % of the volume lost) or, with radius, by weathering (a convex solid's edges round to it, faces stay planar).",
    {
        "name": ref(string("Closed mesh object; it is triangulated and refined to edge_length first, which drops vertex groups and attributes."), "object", EXISTS),
        "amount": number("Wear from 0 to 1 as the share of the largest allowed volume loss to use; give amount, target_convexity or radius.", 0.0, FRACTION),
        "radius": length("Weathering instead of abrasion: round every edge and corner of a closed convex solid to this radius in metres (cut to its inscribed radius), keeping its faces planar, as weathering rounds a joint block; give amount, target_convexity or radius."),
        "target_convexity": number("Stop once the volume over the volume of the convex hull reaches this value (1 is convex); a convex input meets it at once, so use amount.", LEAST_CONVEXITY, FRACTION),
        "iterations": integer("Largest number of curvature-weighted passes.", 1, kit_limits.MAX_ABRADE_ITERATIONS, 100),
        "seed": integer("Random seed of the smooth field that makes some edges wear faster than others.", 0, MAX_SEED, 0),
        "edge_length": length("Edges longer than this in metres are split first so edges have vertices to round; omit for a thirty-second of the longest side."),
        "exposure": boolean("With radius: round by exposure as weathering does, corners most, upper edges more than the base and fresh breaks (fresh slot) least, unevenly along each edge, and make fresh breaks hackly and hollow; false rounds every edge and corner to the radius.", True),
        "unwrap": boolean("Unwrap the result into compact UV islands at one texel density, packed into the texture square; false keeps the refined UVs.", True),
    },
    ["name"],
    slow=True,
    family="wear",
    intents=("round the edges of a rock like river wear", "abrade a fresh fragment so its edges soften", "curvature driven smoothing that keeps large flat faces"),
    nearest=(("chip", "to cut planar chips instead of rounding"), ("displace_noise", "to roughen instead of smoothing")),
)
def abrade(ctx, args):
    obj = get_mesh_object(args["name"])
    if sum(key in args for key in ("amount", "target_convexity", "radius")) > 1:
        raise bad_args("give one of amount, target_convexity and radius")
    if "radius" in args:
        return unwrapped(ctx, obj, args, weather(ctx, obj, args))
    amount, target = args.get("amount"), args.get("target_convexity")
    if amount is None and target is None:
        amount = DEFAULT_AMOUNT
    require_closed(obj.data, obj.name)
    matrix = numpy.array(obj.matrix_world, dtype=numpy.float64)
    local, triangles, uvs, materials, smooth = mesh_triangles(obj.data)
    world = local @ matrix[:3, :3].T + matrix[:3, 3]
    extent = float(numpy.ptp(world, axis=0).max())
    points, triangles, uvs, materials, smooth = refine(world, triangles, uvs, materials, smooth, args.get("edge_length", extent / EDGE_DIVISOR))
    mirrored = numpy.linalg.det(matrix[:3, :3]) < 0.0
    oriented = triangles[:, ::-1] if mirrored else triangles
    box_before = numpy.ptp(points, axis=0)
    moved, done, loss, stopped = abrade_points(points, oriented, edge_table(triangles), amount, target, args["iterations"], args["seed"], extent)
    inverse = numpy.linalg.inv(matrix)
    write_back(obj.data, moved @ inverse[:3, :3].T + inverse[:3, 3], triangles, uvs, materials, smooth)
    return unwrapped(ctx, obj, args, {
        "name": obj.name,
        "iterations_run": done,
        "stopped": stopped,
        "volume_loss": rounded(loss, 6),
        "max_volume_loss": MAX_VOLUME_LOSS,
        "axis_change": [rounded(value, 6) for value in numpy.ptp(moved, axis=0) / box_before - 1.0],
        "convexity": rounded(convexity_of(moved, oriented), 6),
        "mesh": mesh_counts(obj.data),
    })
