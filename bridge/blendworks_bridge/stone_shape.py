"""Shapes of stones by how far water has moved them (rock_shape holds the measures, classes and sources).

A stone starts as a joint block (rock_joints): two joints of each of three sets bound it, each plane scattered on its own,
so its faces are planar and opposite faces not parallel, in the proportions drawn from its history class. Breaks across
the joints knock off corners and edges (chip at BREAK_DEPTH of its size) and smaller chips follow: fresh fracture faces,
which a talus block keeps and older stones weather. The broken block is stretched back to its drawn proportions, since
breaks take most off its longest side. Weathering then rounds its edges and corners by exposure up to the class's
weathering roundness times the radius of the outline's inscribed circle (abrade radius), faces staying planar; only
shore and river stones, which water moved, are abraded on in passes, edges and corners first by their curvature, until
their Wadell roundness reaches the target of their transport. Fresh breaks are hackly and dished, conchoidally on
fine-grained, brittle rock (abrade, rock_breaks). Joint faces undulate: a waviness of WAVINESS of the stone over WAVE of
it, the first-order roughness of joints (ISRM 1978), and a little relief at the scale of the stone (RELIEF of it)
follow, and the stone is unwrapped into packed UV islands (rock_uv); grain, pits and cracks come from the rock material
at render time.
"""
import math

import bpy
import numpy

from . import rock_joints, rock_lithology, rock_shape, rock_uv
from .fragments import fresh_material, write_solid
from .registry import COMMANDS
from .rock_fresh import FRESH_FLAG, fresh_variant, rock_params
from .rock_relief import is_rock_material
from .schema import validate

BREAK_DEPTH = 0.45
DRAW_MARGIN = 0.15
DRAWS = 100
PASS_WEAR = 0.1
MAX_PASSES = 40
EDGE_DIVISOR = 14.0
SHARP_ANGLE = 35.0
WAVINESS = 0.012
WAVE = 0.5
RELIEF = 0.008
GRAIN = 0.25


def mesh_arrays(obj):
    """Vertices (n, 3) in the object's own space and triangles (m, 3) of a mesh object."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    points = numpy.zeros(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    triangles = numpy.zeros(len(mesh.loop_triangles) * 3, dtype=numpy.int64)
    mesh.loop_triangles.foreach_get("vertices", triangles)
    return points.reshape(-1, 3), triangles.reshape(-1, 3)


def volume(points, triangles):
    a, b, c = points[triangles[:, 0]], points[triangles[:, 1]], points[triangles[:, 2]]
    return abs(float(numpy.einsum("ij,ij->i", a, numpy.cross(b, c)).sum()) / 6.0)


def roundness(points):
    """Wadell roundness of a stone lying on its short axis, seen from above (rock_shape.roundness)."""
    return rock_shape.roundness(points)


def shape_of(obj):
    return rock_shape.shape_report(*mesh_arrays(obj))


def run(ctx, command, **args):
    entry = COMMANDS[command]
    return entry.run(ctx, validate(entry.schema, args))


def set_points(obj, points):
    obj.data.vertices.foreach_set("co", numpy.asarray(points, dtype=numpy.float64).ravel())
    obj.data.update()


def normalise(obj):
    """Scale a stone so its longest side is one metre, centre it over the origin and stand its lowest point on it."""
    points, _ = mesh_arrays(obj)
    low, high = points.min(axis=0), points.max(axis=0)
    centre = 0.5 * (low + high)
    shifted = (points - centre) / max(float((high - low).max()), 1e-9)
    shifted[:, 2] -= shifted[:, 2].min()
    set_points(obj, shifted)
    return float(shifted[:, 2].max())


def face_flags(mesh):
    slots = numpy.zeros(len(mesh.polygons), dtype=numpy.int64)
    mesh.polygons.foreach_get("material_index", slots)
    fresh = numpy.array([material is not None and bool(material.get(FRESH_FLAG)) for material in mesh.materials] or [False])
    return fresh[numpy.minimum(slots, len(fresh) - 1)]


def inside(value, bounds):
    low, high = bounds
    margin = DRAW_MARGIN * (high - low)
    return low + margin <= value <= high - margin


def proportions(history, rng):
    """Intermediate and short axes over the long one, drawn from the class's ratios until the block's sphericity and
    flatness lie well inside the class's ranges (DRAW_MARGIN of each range in from its ends), so breaks and wear that
    follow keep the stone in its class."""
    for _ in range(DRAWS):
        intermediate = rng.uniform(*history["intermediate"])
        short = intermediate * rng.uniform(*history["short"])
        spans = (1.0, intermediate, short)
        if inside(rock_shape.sphericity(spans), history["sphericity"]) and inside(rock_shape.flatness(spans), history["flatness"]):
            break
    return intermediate, short


def stretched(points, triangles, spans):
    """Points turned into their own axes (long along x, short along z) and stretched to the given spans; an affine map keeps
    every face planar and a convex solid convex."""
    axes, have, middle = rock_shape.principal_axes(points, triangles)
    if numpy.linalg.det(axes) < 0.0:
        axes[:, 2] = -axes[:, 2]
    return ((points - middle) @ axes) * (numpy.array(spans) / have)


def joint_stone(ctx, name, history, rng, main):
    """A joint block (rock_joints) turned into its own axes and stretched to a long side of one and the intermediate and
    short ratios drawn from the history class, as a mesh object with the main material, and those spans."""
    intermediate, short = proportions(history, rng)
    block = rock_joints.joint_block(rng, [1.0, intermediate, short])
    triangles = numpy.array([[face[0], face[k], face[k + 1]] for face in block.faces for k in range(1, len(face) - 1)])
    block.points = stretched(block.points, triangles, (1.0, intermediate, short))
    mesh = bpy.data.meshes.new(name)
    write_solid(mesh, block, numpy.zeros(3), [main] if main is not None else [])
    stone = bpy.data.objects.new(name, mesh)
    ctx.scene.collection.objects.link(stone)
    return stone, (1.0, intermediate, short)


def only_slot(obj, material):
    mesh = obj.data
    mesh.materials.clear()
    if material is not None:
        mesh.materials.append(material)
    mesh.polygons.foreach_set("material_index", numpy.zeros(len(mesh.polygons), dtype=numpy.int32))


def keep_fresh(obj, main, chosen):
    """Give the main material to every face but the chosen ones, which keep a fresh slot (the rock's fresh variant)."""
    only_slot(obj, main)
    if main is None or not chosen.any():
        return
    obj.data.materials.append(fresh_variant(main) if is_rock_material(main) else fresh_material())
    obj.data.polygons.foreach_set("material_index", chosen.astype(numpy.int32))


def assign_slots(obj, main, fresh_kept):
    """The stone's slots: its material and, where fresh faces stay, the fresh material (the rock's fresh variant); fresh
    faces worn away join the main slot. Returns which faces stay fresh."""
    mesh = obj.data
    is_fresh = face_flags(mesh) & fresh_kept & (main is not None)
    keep_fresh(obj, main, is_fresh)
    return is_fresh


def lithology_of(material):
    return rock_params(material).get("lithology", "granite") if is_rock_material(material) else "granite"


def build_stone(ctx, name, transport, seed, material=None):
    """One stone of a transport from 0 (a fresh fragment) to 1 (a long-rolled cobble): a joint block proportioned for its
    history class, broken and chipped, rounded by weathering, abraded only when water moved it, its surviving fresh faces
    hackly and dished by the rock's conchoidal share, given a little relief and unwrapped. The mesh has its longest side
    one metre and rests on its lowest point at the origin, ready to place at any size. Returns the object, its height and
    its shape."""
    rng = numpy.random.default_rng([seed, 0x570E])
    history_name = rock_shape.history_of(transport)
    history = rock_shape.HISTORIES[history_name]
    main = bpy.data.materials.get(material) if material is not None else None
    stone, spans = joint_stone(ctx, name, history, rng, main)
    run(ctx, "chip", name=name, count=history["breaks"], depth=BREAK_DEPTH, seed=int(rng.integers(1 << 30)), unwrap=False)
    run(ctx, "chip", name=name, count=history["chips"], depth=history["chip_depth"], seed=int(rng.integers(1 << 30)), unwrap=False)
    set_points(stone, stretched(*mesh_arrays(stone), spans))
    cut = face_flags(stone.data)
    keep_fresh(stone, main, cut & (rng.uniform(size=len(cut)) < history["fresh_faces"]))
    edge = 1.0 / EDGE_DIVISOR
    radius = history["weathering"] * rock_shape.outline_inscribed(*mesh_arrays(stone))
    run(ctx, "abrade", name=name, radius=radius, edge_length=edge, seed=int(rng.integers(1 << 30)), unwrap=False)
    target, passes = rock_shape.target_roundness(transport), 0
    while history["abrade"] and passes < MAX_PASSES and shape_of(stone)["roundness"] < target:
        run(ctx, "abrade", name=name, amount=PASS_WEAR, seed=int(rng.integers(1 << 30)), edge_length=edge, unwrap=False)
        passes += 1
    is_fresh = assign_slots(stone, main, history["fresh"])
    run(ctx, "noise_displace", name=name, amplitude=WAVINESS, scale=WAVE, octaves=2, hurst=0.6, seed=int(rng.integers(1 << 30)))
    run(ctx, "noise_displace", name=name, amplitude=RELIEF, scale=GRAIN, octaves=5, hurst=0.5, seed=int(rng.integers(1 << 30)))
    height = normalise(stone)
    covered = rock_uv.unwrap(ctx.view_layer, stone)
    stone.data.polygons.foreach_set("use_smooth", numpy.ones(len(stone.data.polygons), dtype=bool))
    stone.data.set_sharp_from_angle(angle=math.radians(SHARP_ANGLE))
    report = shape_of(stone)
    report.update({"history": history_name, "target_roundness": target, "passes": passes, "fresh_share": float(is_fresh.mean()),
                   "weathering_radius": radius, "uv_coverage": covered})
    return stone, height, report
