import math
import random

import bpy
import numpy

from ....core.errors import bad_args
from .acanthus import acanthus, frieze
from .blade import TURN_STEP, Tooling, blade_mesh, outline_points
from .booleans import MODELLED, PANEL_ATTRIBUTE, WALL, apply_boolean
from .ground import SINK, ground_solid, gouge_radius, prism
from .rosette import rosette, tudor_rose

ROW_SHARE = 0.3
FIT_SHARE = 0.92
FIT_TRIES = 8
FIT_LEAST = 0.5
EYE_SIDES = 16
EYE_LIFT = 0.002


def motif_at(args, field, levels, inset, size):
    rng = random.Random(f"relief:{args['motif']}:{args['seed']}")
    centre = tuple(field.centre)
    if args["motif"] == "frieze":
        return frieze(field, size, args["lobes"], levels, rng, inset)
    if args["motif"] == "rosette":
        return rosette(centre, size / 2.0, args["rings"], args["petals"], args["centre"], levels, rng)
    if args["motif"] == "tudor_rose":
        return tudor_rose(centre, size / 2.0, args["centre"], levels, rng)
    return acanthus(centre, size / 2.0, args["leaves"], args["lobes"], args["flower_rings"], args["centre"], levels, rng, args["petals"])


def footprint(args, field, blades):
    points = numpy.concatenate([outline_points(blade) for blade in blades])
    if args["motif"] == "frieze":
        return 2.0 * float(numpy.abs(points[:, 1] - field.centre[1]).max())
    return 2.0 * float(numpy.linalg.norm(points - field.centre, axis=1).max())


def motif_parts(args, field, levels, inset):
    room = field.inner_size(inset)
    scale = args.get("scale", float(room[1] if args["motif"] == "frieze" else room.min()) * FIT_SHARE)
    blades, _ = motif_at(args, field, levels, inset, scale)
    return scale, scale * scale / footprint(args, field, blades)


def eye_solid(point, radius, bottom):
    angles = numpy.linspace(0.0, math.tau, EYE_SIDES, endpoint=False)
    ring = numpy.column_stack([numpy.cos(angles), numpy.sin(angles)])
    bends = numpy.linspace(0.0, math.pi / 2.0, 5)[1:-1]
    layers = [(1.0, EYE_LIFT), (1.0, bottom + radius)] + [(math.cos(bend), bottom + radius - radius * math.sin(bend)) for bend in bends]
    verts = [(point[0] + radius * share * c, point[1] + radius * share * s, z) for share, z in layers for c, s in ring]
    verts.append((point[0], point[1], bottom))
    faces = [tuple(range(EYE_SIDES))]
    for layer in range(len(layers) - 1):
        for index in range(EYE_SIDES):
            a, b = layer * EYE_SIDES + index, layer * EYE_SIDES + (index + 1) % EYE_SIDES
            faces.append((a, a + EYE_SIDES, b + EYE_SIDES, b))
    last, tip = (len(layers) - 1) * EYE_SIDES, len(verts) - 1
    faces += [(last + (index + 1) % EYE_SIDES, last + index, tip) for index in range(EYE_SIDES)]
    kinds = [MODELLED] + [WALL if layer == 0 else MODELLED for layer in range(len(layers) - 1) for _ in range(EYE_SIDES)] + [MODELLED] * EYE_SIDES
    return numpy.array(verts), faces, kinds


def placed(face, verts, faces, kinds):
    verts = numpy.asarray(verts, dtype=float)
    return face.to_local(verts), faces, verts[:, :2], kinds


def tooling_for(face, args, gouge, detail):
    bottom = -args["depth"] - min(SINK, (face.thickness - args["depth"]) / 3.0)
    return Tooling(gouge_radius(gouge), gouge["width"], gouge["width"] * ROW_SHARE * detail, args["draft"], bottom, -args["depth"], TURN_STEP * detail)


def planned(face, field, args, gouge, levels, detail):
    tooling = tooling_for(face, args, gouge, detail)
    inset = args["depth"] * math.tan(math.radians(args["draft"]))
    scale, size = motif_parts(args, field, levels, inset)
    reach = float(field.inner_size(inset).min()) / 2.0
    for _ in range(FIT_TRIES):
        blades, eyes = motif_at(args, field, levels, inset, size)
        solids = [blade_mesh(blade, tooling) for blade in blades]
        overflow = max(float(field.outside(ground, inset).max()) for _, _, _, ground in solids)
        if overflow <= 1e-6 or "scale" in args:
            break
        shrink = max(FIT_LEAST, 1.0 - overflow / reach) * FIT_SHARE
        scale, size = scale * shrink, size * shrink
    if overflow > 1e-6:
        raise bad_args(f"the {args['motif']} at scale {scale:.3f} m overflows its field by {overflow:.4f} m; make the field larger or the scale smaller")
    return tooling, scale, solids, eyes


def pocket_solid(ctx, obj, face, field, args, gouge, detail):
    verts, faces, kinds = prism(field, args["depth"], args["draft"], 0.0 if args["ground"] == "smooth" else SINK)
    floor = ground_solid(field, args["depth"], args["ground"], gouge, args["seed"], detail)
    if floor is None:
        return placed(face, verts, faces, kinds)
    mesh = bpy.data.meshes.new("__relief_pocket")
    mesh.from_pydata([tuple(point) for point in face.to_local(verts)], [], faces)
    mesh.uv_layers.new(name=obj.data.uv_layers.active.name if obj.data.uv_layers.active else "UVMap")
    mesh.attributes.new(PANEL_ATTRIBUTE, "INT", "FACE").data.foreach_set("value", numpy.asarray(kinds, dtype=numpy.int32))
    pocket = bpy.data.objects.new("__relief_pocket", mesh)
    pocket.matrix_world = obj.matrix_world.copy()
    ctx.scene.collection.objects.link(pocket)
    try:
        apply_boolean(ctx, pocket, [placed(face, *floor)], "DIFFERENCE")
        points = numpy.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", points)
        points = points.reshape(-1, 3)
        found = numpy.zeros(len(mesh.polygons), dtype=numpy.int32)
        mesh.attributes[PANEL_ATTRIBUTE].data.foreach_get("value", found)
        return points, [tuple(polygon.vertices) for polygon in mesh.polygons], face.to_face(points)[:, :2], found
    finally:
        bpy.data.objects.remove(pocket, do_unlink=True)
        bpy.data.meshes.remove(mesh)


def carve_once(ctx, obj, face, field, args, gouge, levels, detail):
    tooling, scale, solids, eyes = planned(face, field, args, gouge, levels, detail)
    clear_flags(obj.data)
    apply_boolean(ctx, obj, [pocket_solid(ctx, obj, face, field, args, gouge, detail)], "DIFFERENCE")
    apply_boolean(ctx, obj, [placed(face, verts, faces, kinds) for verts, faces, kinds, _ in solids], "UNION")
    apply_boolean(ctx, obj, [placed(face, *eye_solid(point, radius, bottom)) for point, radius, bottom in eyes], "DIFFERENCE")
    return {"scale": scale, "elements": len(solids), "eyes": len(eyes), "row_step": tooling.step}


def clear_flags(mesh):
    attribute = mesh.attributes.get(PANEL_ATTRIBUTE)
    if attribute is not None:
        attribute.data.foreach_set("value", numpy.zeros(len(mesh.polygons), dtype=numpy.int32))

