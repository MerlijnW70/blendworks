"""The export_ground command: terrain tiles written as height rasters and named ground-layer masks with a JSON sidecar."""

import json
import os

import numpy

from .. import raster_files
from ..ground_layers import LAYER_ATTRIBUTES
from ....core.errors import bad_args
from ....core.limits_parts import PATH_LENGTH
from ....core.registry import command
from ..limits_landform import MAX_EXPORT_TILES
from ....core.schema import EXISTS, array, ref, string
from ....core.util import get_mesh_object

COVER_CLASSES = ("rock", "soil", "talus", "sediment")
COVER_LEAST = 0.05
GRID_TOLERANCE = 1e-4


def grid_of(obj):
    count = len(obj.data.vertices)
    points = numpy.zeros(count * 3, dtype=numpy.float32)
    obj.data.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3)
    location = numpy.array(obj.matrix_world.translation, dtype=numpy.float64)
    xs = numpy.unique(numpy.round(points[:, 0].astype(numpy.float64), 4))
    ys = numpy.unique(numpy.round(points[:, 1].astype(numpy.float64), 4))
    if xs.size * ys.size != count or xs.size < 2 or ys.size < 2:
        raise bad_args(f"{obj.name} is not a regular height grid of rows and columns")
    order = numpy.lexsort((points[:, 0], points[:, 1]))
    spacing = (float(xs[1] - xs[0]), float(ys[1] - ys[0]))
    if numpy.ptp(numpy.diff(xs)) > GRID_TOLERANCE or numpy.ptp(numpy.diff(ys)) > GRID_TOLERANCE:
        raise bad_args(f"{obj.name} has uneven vertex spacing")
    return order, (ys.size, xs.size), spacing, (float(location[0] + xs[0]), float(location[1] + ys[0])), points[order, 2].reshape(ys.size, xs.size)


def attribute_grid(obj, name, order, shape):
    found = obj.data.attributes.get(name)
    if found is None or found.domain != "POINT" or found.data_type != "FLOAT":
        return None
    values = numpy.zeros(len(obj.data.vertices), dtype=numpy.float32)
    found.data.foreach_get("value", values)
    return values[order].reshape(shape).astype(numpy.float64)


def cover_classes(layers):
    shape = next(iter(layers.values())).shape
    found = numpy.zeros(shape, dtype=numpy.int64)
    for index, name in enumerate(COVER_CLASSES[1:], start=1):
        if name in layers:
            found = numpy.where(layers[name] >= COVER_LEAST, index, found)
    return found


def quantised(values, low, high, depth):
    top = (1 << depth) - 1
    span = max(high - low, 1e-12)
    return numpy.clip(numpy.floor((values - low) / span * top + 0.5), 0, top).astype(numpy.int64)


@command(
    "export_ground",
    "Write terrain tiles as 16-bit PNG and 32-bit EXR heights, named ground-layer masks and land-cover classes, with JSON sidecars.",
    {
        "names": array(ref(string("A terrain tile: a regular grid mesh."), "object", EXISTS), "Tiles to write; tiles that share an edge share its samples.", 1, MAX_EXPORT_TILES),
        "folder": string("Folder inside the workspace for the files.", max_length=PATH_LENGTH),
        "layer_depth": string("Bits of the layer masks.", ["8", "16"], "16"),
    },
    ["names", "folder"],
    writes_files=True,
    destructive=True,
    destructive_when="the folder holds files of the same names",
    family="export",
    intents=("export a heightmap and splat masks for a game engine", "write terrain layers as raster tiles"),
    nearest=(("export", "for meshes as glb, fbx or obj"), ("image_save", "for one image")),
)
def export_ground(ctx, args):
    depth = int(args["layer_depth"])
    folder = ctx.workspace.output(os.path.join(args["folder"], "tiles.json"), (".json",))
    folder = os.path.dirname(folder)
    os.makedirs(folder, exist_ok=True)
    tiles = []
    for name in args["names"]:
        obj = get_mesh_object(name)
        order, shape, spacing, origin, heights = grid_of(obj)
        layers = {key: attribute_grid(obj, attribute, order, shape) for key, attribute in LAYER_ATTRIBUTES.items()}
        layers = {key: value for key, value in layers.items() if value is not None}
        tiles.append((name, shape, spacing, origin, heights, layers))
    low = min(float(tile[4].min()) for tile in tiles)
    high = max(float(tile[4].max()) for tile in tiles)
    written = []
    for name, shape, spacing, origin, heights, layers in tiles:
        files = {"height_png": f"{name}_height.png", "height_exr": f"{name}_height.exr"}
        with open(os.path.join(folder, files["height_png"]), "wb") as handle:
            handle.write(raster_files.png_bytes(quantised(heights, low, high, 16), 16))
        with open(os.path.join(folder, files["height_exr"]), "wb") as handle:
            handle.write(raster_files.exr_bytes(heights))
        scales = {}
        for key, values in layers.items():
            top = float(max(values.max(), 0.0))
            scales[key] = {"file": f"{name}_{key}.png", "low": float(min(values.min(), 0.0)), "high": top, "bits": depth}
            with open(os.path.join(folder, scales[key]["file"]), "wb") as handle:
                handle.write(raster_files.png_bytes(quantised(values, scales[key]["low"], top, depth), depth))
        classes = cover_classes(layers) if layers else numpy.zeros(shape, dtype=numpy.int64)
        files["cover"] = f"{name}_cover.png"
        with open(os.path.join(folder, files["cover"]), "wb") as handle:
            handle.write(raster_files.png_bytes(classes, 8))
        sidecar = {"tile": name, "origin": [round(origin[0], 6), round(origin[1], 6)], "spacing": [round(spacing[0], 6), round(spacing[1], 6)],
                   "rows": shape[0], "columns": shape[1], "units": "m", "height_range": [low, high], "row_0": "south", "files": files,
                   "layers": scales, "cover_classes": list(COVER_CLASSES), "cover_least_depth": COVER_LEAST}
        with open(os.path.join(folder, f"{name}.json"), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(sidecar, handle, indent=2, sort_keys=True)
        written.append({"tile": name, "sidecar": ctx.workspace.relative(os.path.join(folder, f"{name}.json")), "rows": shape[0], "columns": shape[1]})
    return {"tiles": written, "height_range": [low, high], "folder": ctx.workspace.relative(folder)}
