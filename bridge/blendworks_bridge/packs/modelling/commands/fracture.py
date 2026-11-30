"""The fracture command: breaks a closed convex solid into closed convex pieces."""

import bpy
import numpy

from ....core import kit_limits
from ...terrain import rock_joints, rock_uv
from ....core.errors import bad_args, failed
from ..fracturing import binary_pieces, seed_points, voronoi_cells
from ..fragments import UV_NAME, plan_fresh_material, require_convex, slot_layout, solid_from_object, solid_stats, write_solid
from ....core.registry import command
from ....core.limits import LEAST_JOINT_CONCENTRATION, MAX_JOINT_CONCENTRATION, MAX_LENGTH, MAX_SEED, PAIR
from ....core.schema import EXISTS, array, boolean, integer, length, number, ref, string
from ....core.util import get_mesh_object, rounded

MODES = ("binary", "voronoi", "joints")


def piece_name(base, number):
    return f"{base}_piece_{number:03d}"


def make_piece(source, name, solid, slots):
    origin = solid.centroid()
    mesh = bpy.data.meshes.new(name)
    write_solid(mesh, solid, origin, slots)
    obj = bpy.data.objects.new(name, mesh)
    for collection in source.users_collection or [bpy.context.scene.collection]:
        collection.objects.link(obj)
    obj.location = tuple(origin)
    return obj


def plan_fracture(args, state):
    """The pieces are name_piece_000 and on, as many as asked for (fewer only when min_size leaves no room; with joints as
    many as the joints cut, at most pieces); the source goes unless keep_original."""
    plan_fresh_material(args, state)
    for number in range(args["pieces"]):
        state.add("object", piece_name(args["name"], number))
    if not args["keep_original"]:
        state.remove("object", args["name"])


@command(
    "fracture",
    "Break a closed convex solid into closed convex pieces by exact plane cuts: binary splits, Voronoi cells or blocks between joint sets; cut faces get a fresh-break slot, pieces packed UVs.",
    {
        "name": ref(string("Closed convex mesh object to break; its transform is baked into the pieces (metres)."), "object", EXISTS),
        "pieces": integer("Number of pieces (fewer if min_size leaves no room).", PAIR, kit_limits.MAX_FRACTURE_PIECES, 8),
        "mode": string("binary splits the largest piece by a random plane near its centroid again and again (blocky fragments, about 6 faces and 8 vertices each); voronoi cuts cells by bisector planes between random seed points; joints cuts along two steep joint sets crossing at 60 to 90 degrees and a set of sheeting joints, as granite and other massive rock break into blocks.", list(MODES), "binary"),
        "spacing": array({"type": "number", "exclusiveMinimum": 0, "maximum": MAX_LENGTH}, "joints: mean spacing in metres of the two steep joint sets and the sheeting joints; gaps are negative exponential about it (Priest and Hudson 1976). Default: wide granite joints (ISRM 1978).", 3, 3, list(rock_joints.SPACING)),
        "dispersion": number("joints: Fisher concentration of each set's poles; 10 to 100 is the range of measured joint sets (Priest 1993), higher is more nearly parallel.", LEAST_JOINT_CONCENTRATION, MAX_JOINT_CONCENTRATION, rock_joints.DISPERSION),
        "seed": integer("Random seed; the same seed gives the same pieces.", 0, MAX_SEED, 0),
        "min_size": length("Smallest allowed thickness of a piece in metres: the distance from any face plane of the piece to its farthest point; 0.0001 allows slivers.", 0.01),
        "fresh_material": ref(string("Existing material for the fresh faces' own slot; default creates FreshBreak."), "material", EXISTS),
        "keep_original": boolean("Keep the source object beside its pieces instead of deleting it.", False),
        "unwrap": boolean("Unwrap every piece into compact UV islands at one texel density packed into the texture square; false keeps box-mapped UVs in metres.", True),
    },
    ["name"],
    slow=True,
    plan=plan_fracture,
    family="shapes",
    intents=("break a boulder into blocky fragments", "fracture a block into voronoi shards", "shatter a rock into pieces that add up to the original"),
    nearest=(("boolean", "to cut with cutters you place yourself"), ("chip", "to knock small corners off one stone")),
)
def fracture(ctx, args):
    source = get_mesh_object(args["name"])
    ctx.view_layer.update()
    solid = solid_from_object(source, ctx.depsgraph())
    require_convex(solid, source.name)
    slots, fresh = slot_layout(source.data, args.get("fresh_material"))
    rng = numpy.random.default_rng(args["seed"])
    min_size = args["min_size"]
    if args["mode"] == "binary":
        cells = binary_pieces(solid, args["pieces"], rng, min_size, fresh)
    elif args["mode"] == "joints":
        cells = rock_joints.joint_cells(solid, rng, args["spacing"], args["dispersion"], fresh, min_size)
        if len(cells) > args["pieces"]:
            raise bad_args(f"the joints cut {source.name} into {len(cells)} pieces, more than pieces {args['pieces']}; raise pieces or spacing")
    else:
        seeds = seed_points(solid, args["pieces"], rng, min_size)
        if len(seeds) < 2:
            raise failed(f"{source.name} has no room for two Voronoi seeds {min_size} m apart; lower min_size")
        cells = voronoi_cells(solid, seeds, fresh)
    if len(cells) < 2:
        raise failed(f"{source.name} could not be cut into pieces of at least {min_size} m; lower min_size")
    names = [piece_name(source.name, number) for number in range(len(cells))]
    taken = [name for name in names if name in bpy.data.objects]
    if taken:
        raise bad_args(f"an object named {taken[0]} already exists")
    objects = [make_piece(source, name, cell, slots) for name, cell in zip(names, cells)]
    if args["unwrap"]:
        ctx.view_layer.update()
        for obj in objects:
            rock_uv.unwrap(ctx.view_layer, obj)
    total = sum(cell.volume() for cell in cells)
    original = solid.volume()
    counts = numpy.array([solid_stats(cell) for cell in cells], dtype=float)
    if not args["keep_original"]:
        mesh = source.data
        bpy.data.objects.remove(source)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    return {
        "name": args["name"],
        "mode": args["mode"],
        "pieces": names,
        "volumes": [rounded(cell.volume(), 9) for cell in cells],
        "centres": [[rounded(value, 6) for value in cell.centroid()] for cell in cells],
        "count": len(names),
        "original_volume": rounded(original, 9),
        "pieces_volume": rounded(total, 9),
        "volume_error": rounded(abs(total - original) / original, 9),
        "mean_faces": rounded(counts[:, 0].mean(), 4),
        "mean_vertices": rounded(counts[:, 1].mean(), 4),
        "fresh_slot": fresh,
        "fresh_material": slots[fresh].name,
        "uv_map": UV_NAME,
        "unwrapped": args["unwrap"],
    }
