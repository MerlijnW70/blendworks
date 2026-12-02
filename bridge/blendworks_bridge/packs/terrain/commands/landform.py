"""The landform command: a landform grown by its processes on a stated geology, as tiles carrying its named ground layers."""

from .. import fluvial_mesh, landforms, strata_material
from ..landform_presets import PRESETS
from ..limits_landform import LEAST_LANDFORM_CELL, LEAST_LANDFORM_SIDE, MAX_LANDFORM_CELL, MAX_LANDFORM_SIDE, MAX_LANDFORM_SIZE
from ..limits_fluvial import MAX_FLUVIAL_TILES
from ....core.limits import MAX_SEED
from ....core.registry import command
from ....core.schema import CREATES, integer, number, ref, string


def side_of(args):
    preset = PRESETS[args["kind"]]
    size = args.get("size", preset["size"])
    cell = args.get("cell", preset["cell"])
    return int(round(size / cell)) + 1, size / (int(round(size / cell))), size


def landform_rules(args):
    side, cell, size = side_of(args)
    if LEAST_LANDFORM_SIDE.plain() <= side <= MAX_LANDFORM_SIDE.plain():
        return []
    return [{"argument": "args.size", "value": size, "limit": {"name": MAX_LANDFORM_SIDE.key, "value": MAX_LANDFORM_SIDE.plain()},
             "message": f"args.size {size:g} m at a {cell:g} m cell makes {side} cells a side; a landform takes {LEAST_LANDFORM_SIDE.plain()} to "
                        f"{MAX_LANDFORM_SIDE.plain()} ({MAX_LANDFORM_SIDE.reason})", "instead": "a larger cell for a larger area"}]


@command(
    "landform",
    "Grow an escarpment, glacial valley, cliff coast or dune field from its processes on layered rock, with named ground layers.",
    {
        "name": ref(string("Base name of the tiles; they are named name_i_j and must be unused."), "object", CREATES),
        "kind": string("The landform and the processes that make it.", list(PRESETS), "escarpment"),
        "size": number("Side of the square area in metres. Default: the kind's.", None, MAX_LANDFORM_SIZE, exclusive_minimum=0.0),
        "cell": number("Cell size in metres. Default: the kind's.", LEAST_LANDFORM_CELL, MAX_LANDFORM_CELL),
        "seed": integer("Seed of the starting relief, the joints and the wind's draws.", 0, MAX_SEED, 0),
        "tiles": integer("Tiles a side.", 1, MAX_FLUVIAL_TILES, 1),
    },
    ["name"],
    rules=landform_rules,
    slow=True,
    destructive=True,
    family="shapes",
    intents=("an escarpment or cliff band from layered rock", "a glacial valley with cirques, aretes and moraines", "a cliff coast with stacks and a beach",
             "a dune field of barchans, transverse or linear dunes", "talus cones and scree below cliffs"),
    nearest=(("fluvial_terrain", "for a whole range shaped by rivers alone"), ("heightfield", "for noise terrain tiles")),
)
def landform(ctx, args):
    side, cell, _ = side_of(args)
    layers, strata, report = landforms.build(args["kind"], side, cell, args["seed"])
    grids = layers.grids()
    grids["height"] = layers.height()
    source = layers.extra.get("talus_source")

    def decorate(mesh, block):
        if source is not None:
            strata_material.write_talus_colors(mesh, source[block].astype(int))

    tiles = fluvial_mesh.build_layer_tiles(ctx, args["name"], layers, cell, args["tiles"], decorate)
    material = strata_material.strata_material(f"{args['name']}_ground", strata)
    for tile in tiles:
        ctx.scene.objects[tile].data.materials.append(material)
    return {"tiles": tiles, "side": side, "cell": round(cell, 6), "kind": args["kind"], "layers": sorted(grids), **report}
