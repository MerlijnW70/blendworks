import time

import bpy
import numpy

from ....core.errors import BridgeError, bad_args, not_found
from ....core.limits import FEWEST_SIDES, MAX_COORDINATE, MAX_CURVE_POINTS, MAX_EROSION_TILES, MAX_LENGTH, MAX_NAMES, PAIR
from ....core.mesh_attributes import ATTRIBUTES, polygon_vertex_index, world_arrays, write_attributes, write_float_attribute
from ....core.registry import command
from ....core.schema import EXISTS, array, length, names, number, obj, points2, ref, string
from ....core.util import get_mesh_object, rounded
from ..grading import grade_heights, point_to_polygon_distance, point_to_polyline_distance
from ..heightgrid import TileSet
from .erode import refresh_attributes, tile_objects

PAD_SCHEMA = obj(
    {
        "polygon": points2("Pad outline [x, y] points in world metres (at least 3).", FEWEST_SIDES, MAX_CURVE_POINTS),
        "height": number("Target world Z in metres; defaults to mean Z inside polygon or nearest vertex Z.", -MAX_COORDINATE, MAX_COORDINATE),
        "blend": length("Smooth transition width outside the pad in metres.", 2.0),
        "material": ref(string("Existing material name to assign to faces inside the pad."), "material", EXISTS),
    },
    ["polygon"],
)

PATH_SCHEMA = obj(
    {
        "points": points2("Path centreline [x, y] points in world metres (at least 2).", PAIR, MAX_CURVE_POINTS),
        "width": length("Full path width in metres.", 2.0),
        "blend": length("Smooth transition width outside the path edges in metres.", 1.5),
        "depth": number("Signed Z offset at the path edges in metres (negative cuts down).", -MAX_LENGTH, MAX_LENGTH, -0.08),
        "crown": number("Signed Z arch added at the path centreline in metres.", -MAX_LENGTH, MAX_LENGTH, 0.02),
        "material": ref(string("Existing material name to assign to faces within width / 2 of the path."), "material", EXISTS),
    },
    ["points"],
)


def _resolve_materials(pads, paths):
    resolved = {}
    for item in (*pads, *paths):
        mat_name = item.get("material")
        if mat_name is not None and mat_name not in resolved:
            material = bpy.data.materials.get(mat_name)
            if material is None:
                raise not_found(f"material {mat_name} not found")
            resolved[mat_name] = material
    return resolved


def _material_slot(mesh, material):
    for index, existing in enumerate(mesh.materials):
        if existing is material:
            return index
    mesh.materials.append(material)
    return len(mesh.materials) - 1


def _assign_materials(target, pads, paths, materials, surface_faces=None):
    if not materials:
        return
    mesh = target.data
    count = len(mesh.polygons)
    limit = count if surface_faces is None else surface_faces
    centers = numpy.empty(count * 3)
    mesh.polygons.foreach_get("center", centers)
    matrix = numpy.array(target.matrix_world)
    world = centers.reshape(count, 3)[:limit] @ matrix[:3, :3].T + matrix[:3, 3]
    cx, cy = world[:, 0], world[:, 1]
    indices = numpy.empty(count, dtype=numpy.int32)
    mesh.polygons.foreach_get("material_index", indices)
    for pad in pads:
        mat_name = pad.get("material")
        if mat_name is not None:
            slot = _material_slot(mesh, materials[mat_name])
            indices[:limit][point_to_polygon_distance(cx, cy, pad["polygon"]) == 0.0] = slot
    for path in paths:
        mat_name = path.get("material")
        if mat_name is not None:
            slot = _material_slot(mesh, materials[mat_name])
            indices[:limit][point_to_polyline_distance(cx, cy, path["points"]) <= 0.5 * float(path["width"])] = slot
    mesh.polygons.foreach_set("material_index", indices)


def _read_mesh_mask(target, mask_name):
    if mask_name is None:
        return None
    count = len(target.data.vertices)
    group = target.vertex_groups.get(mask_name)
    attribute = target.data.attributes.get(mask_name)
    if group is not None:
        values = numpy.zeros(count)
        for vertex in target.data.vertices:
            for assignment in vertex.groups:
                if assignment.group == group.index:
                    values[vertex.index] = assignment.weight
        return numpy.clip(values, 0.0, 1.0)
    if attribute is not None and attribute.data_type == "FLOAT" and attribute.domain == "POINT":
        values = numpy.empty(len(attribute.data))
        attribute.data.foreach_get("value", values)
        return numpy.clip(values, 0.0, 1.0)
    raise not_found(f"{target.name} has no vertex group or float point attribute named {mask_name}")


def _vertex_areas(mesh):
    areas = numpy.empty(len(mesh.polygons))
    mesh.polygons.foreach_get("area", areas)
    totals = numpy.empty(len(mesh.polygons), dtype=numpy.int64)
    mesh.polygons.foreach_get("loop_total", totals)
    faces, corners = polygon_vertex_index(mesh)
    vert_area = numpy.zeros(len(mesh.vertices))
    numpy.add.at(vert_area, corners, areas[faces] / numpy.maximum(totals[faces], 1))
    return vert_area


def _grade_tiles(tiles, pads, paths, mask_name, materials):
    base_x = min(tile.origin[0] for tile in tiles.tiles)
    base_y = min(tile.origin[1] for tile in tiles.tiles)
    rows, cols = tiles.shape
    xs, ys = numpy.meshgrid(base_x + numpy.arange(cols) * tiles.spacing[0], base_y + numpy.arange(rows) * tiles.spacing[1])
    before = tiles.heights()
    mask = None
    if mask_name is not None:
        mask = numpy.zeros(tiles.shape)
        for place, tile in tiles.places.items():
            window = tiles.window(place)
            mask[window] = numpy.maximum(mask[window], tile.weights(mask_name))
    after, pad_w, path_w = grade_heights(xs, ys, before, pads, paths, mask)
    for place, tile in tiles.places.items():
        window = tiles.window(place)
        tile.store(after[window])
        total = len(tile.obj.data.vertices)
        for attr_name, values in (("graded_pad", pad_w[window]), ("graded_path", path_w[window])):
            padded = numpy.zeros(total)
            padded[: tile.resolution**2] = values.ravel()
            write_float_attribute(tile.obj.data, attr_name, padded)
        _assign_materials(tile.obj, pads, paths, materials, (tile.resolution - 1) ** 2)
    cell_area = tiles.spacing[0] * tiles.spacing[1]
    change = after - before
    cut = float(numpy.maximum(-change, 0.0).sum() * cell_area)
    fill = float(numpy.maximum(change, 0.0).sum() * cell_area)
    attrs = {tile.obj.name: refresh_attributes(tile) for tile in tiles.tiles if any(name in tile.obj.data.attributes for name in ATTRIBUTES)}
    return [tile.obj.name for tile in tiles.tiles], after, cut, fill, attrs


def _grade_mesh(target, pads, paths, mask_name, materials):
    world, _ = world_arrays(target)
    before = world[:, 2]
    mask = _read_mesh_mask(target, mask_name)
    after, pad_w, path_w = grade_heights(world[:, 0], world[:, 1], before, pads, paths, mask)
    updated = world.copy()
    updated[:, 2] = after
    inv = numpy.array(target.matrix_world.inverted())
    local = updated @ inv[:3, :3].T + inv[:3, 3]
    target.data.vertices.foreach_set("co", local.ravel())
    target.data.update()
    write_float_attribute(target.data, "graded_pad", pad_w)
    write_float_attribute(target.data, "graded_path", path_w)
    _assign_materials(target, pads, paths, materials)
    areas = _vertex_areas(target.data)
    change = after - before
    cut = float(numpy.maximum(-change, 0.0) @ areas)
    fill = float(numpy.maximum(change, 0.0) @ areas)
    present = [name for name in ATTRIBUTES if name in target.data.attributes]
    attrs = {target.name: write_attributes(target, present)} if present else {}
    return [target.name], after, cut, fill, attrs


@command(
    "terrain_grade",
    "Grade flat site pads and crowned or cut paths into heightfield tiles or general terrain meshes, writing grading masks and optional face materials.",
    {
        "name": ref(string("Terrain mesh object to grade (heightfield tile or general mesh)."), "object", EXISTS),
        "names": ref(names("Neighbouring heightfield tiles to grade together with name as one grid, keeping shared edges equal.", 1, MAX_EROSION_TILES), "object", EXISTS),
        "pads": array(PAD_SCHEMA, "Flat or levelled site pads to grade into the terrain.", max_items=MAX_NAMES),
        "paths": array(PATH_SCHEMA, "Paths, tracks or roads to cut or crown along polylines.", max_items=MAX_NAMES),
        "mask": string("Vertex group or float point attribute (0 to 1) scaling how much each vertex may change; 0 protects it."),
    },
    ["name"],
    slow=True,
    family="shapes",
    intents=("grade flat building pads and cut paths into terrain", "level a site pad with smooth blend slopes on a heightfield", "carve a crowned footpath or road across a terrain mesh"),
    nearest=(("heightfield", "to build the terrain mesh first"), ("erode", "for natural thermal and hydraulic weathering")),
)
def terrain_grade(ctx, args):
    started = time.perf_counter()
    pads = args.get("pads") or []
    paths = args.get("paths") or []
    if not pads and not paths:
        raise bad_args("provide at least one pad or path to grade")
    materials = _resolve_materials(pads, paths)
    mask_name = args.get("mask")
    if args.get("names"):
        tiles = TileSet(tile_objects(args))
        tile_names, after, cut, fill, attrs = _grade_tiles(tiles, pads, paths, mask_name, materials)
    else:
        target = get_mesh_object(args["name"])
        try:
            tiles = TileSet([target])
        except BridgeError:
            tiles = None
        if tiles is not None:
            tile_names, after, cut, fill, attrs = _grade_tiles(tiles, pads, paths, mask_name, materials)
        else:
            tile_names, after, cut, fill, attrs = _grade_mesh(target, pads, paths, mask_name, materials)
    ctx.view_layer.update()
    return {
        "name": args["name"],
        "tiles": tile_names,
        "pads_applied": len(pads),
        "paths_applied": len(paths),
        "cut_volume": rounded(cut, 9),
        "fill_volume": rounded(fill, 9),
        "height_range": [rounded(float(after.min()), 9), rounded(float(after.max()), 9)],
        "attributes": attrs,
        "seconds": rounded(time.perf_counter() - started, 3),
    }
