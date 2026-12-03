import bmesh
import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ...core.errors import failed
from ...core.topology import manifold_report
from ..modelling.commands.modifiers import apply_modifiers
from .glass_calls import run
from .glass_applied import applied_parts
from .glass_cutting import cutters_for
from .glass_shader import GROUND, POLISHED, glass_material

SOLVERS = ("MANIFOLD", "EXACT")
POLISH_SOURCE = "process: a freshly cut face is ground grey and matt; it is polished bright on cork and felt wheels with pumice and cerium or tin oxide, or by dipping in hydrofluoric and sulphuric acid (acid polish)"


def cut_material(piece):
    finish = {cut.get("polish", "none") for cut in piece.get("cuts", [])}
    polished = finish <= {"wheel", "acid"}
    suffix = "polished" if polished else "ground"
    oxides = piece.get("oxides")
    return glass_material(f"glass_{piece['glass']}_cut_{suffix}", piece["glass"], oxides, POLISHED if polished else GROUND)


def is_closed(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        return manifold_report(bm)["manifold"]
    finally:
        bm.free()


def cutter_objects(cutters, material):
    objects = []
    for index, (verts, faces) in enumerate(cutters):
        mesh = bpy.data.meshes.new(f"glass_cutter_{index}")
        mesh.from_pydata([tuple(map(float, co)) for co in verts], [], faces)
        mesh.validate(verbose=False)
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(mesh)
        finally:
            bm.free()
        mesh.materials.append(material)
        objects.append(bpy.data.objects.new(mesh.name, mesh))
    return objects


def subtracted(ctx, obj, objects, operation="DIFFERENCE"):
    collection = bpy.data.collections.new(f"{obj.name}_cutters")
    for cutter in objects:
        collection.objects.link(cutter)
        cutter.matrix_world = obj.matrix_world.copy()
    try:
        for solver in SOLVERS:
            keep = obj.data.copy()
            modifier = obj.modifiers.new(name="Glass Cut", type="BOOLEAN")
            modifier.operation = operation
            modifier.operand_type = "COLLECTION"
            modifier.collection = collection
            modifier.solver = solver
            apply_modifiers(ctx, obj, [modifier.name])
            if is_closed(obj.data) and len(obj.data.polygons) > 0:
                bpy.data.meshes.remove(keep)
                return solver
            obj.data, old = keep, obj.data
            bpy.data.meshes.remove(old)
        raise failed(f"{obj.name}: the {operation.lower()} leaves the glass open")
    finally:
        for cutter in objects:
            mesh = cutter.data
            bpy.data.objects.remove(cutter)
            bpy.data.meshes.remove(mesh)
        bpy.data.collections.remove(collection)


UNCUT_DISTANCE = 1e-6
SLIVER_DISTANCE = 1e-7


SEPARATION = 1e-7
SEPARATION_SOURCE = "numerics: symmetric cut patterns make three cut edges meet in one exact point, which a boolean resolves into coincident vertices; each cutter is moved by its index times 0.1 um along its own height, far below any visible size, so no three edges meet exactly"


def separated(cutters):
    moved = []
    for index, (verts, faces) in enumerate(cutters):
        centre = verts.mean(axis=0)
        lowest = verts[numpy.argmin(numpy.einsum("ij,j->i", verts - centre, numpy.ones(3)))]
        direction = centre - lowest
        direction /= max(float(numpy.linalg.norm(direction)), 1e-12)
        moved.append((verts + direction * SEPARATION * (index + 1), faces))
    return moved


def tidied(ctx, obj):
    keep = obj.data.copy()
    try:
        run(ctx, "clean_mesh", name=obj.name)
    except Exception:
        pass
    triangulated_cleanly(obj.data)
    if is_closed(obj.data):
        bpy.data.meshes.remove(keep)
        return
    obj.data, old = keep, obj.data
    bpy.data.meshes.remove(old)


def triangulated_cleanly(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=SLIVER_DISTANCE)
        bmesh.ops.dissolve_degenerate(bm, dist=SLIVER_DISTANCE, edges=bm.edges)
        bmesh.ops.triangulate(bm, faces=[face for face in bm.faces if len(face.verts) > 3], quad_method="BEAUTY", ngon_method="BEAUTY")
        bmesh.ops.dissolve_degenerate(bm, dist=SLIVER_DISTANCE, edges=bm.edges)
        bm.to_mesh(mesh)
    finally:
        bm.free()


def marked_cut_faces(mesh, before, slot):
    count = 0
    for polygon in mesh.polygons:
        nearest = before.find_nearest(polygon.center)
        if nearest[0] is None or nearest[3] > UNCUT_DISTANCE:
            polygon.material_index = slot
            count += 1
    return count


def applied_cuts(ctx, obj, piece):
    cuts = piece.get("cuts", [])
    if not cuts:
        return None
    material = cut_material(piece)
    obj.data.materials.append(material)
    cutters = separated([cutter for cut in cuts for cutter in cutters_for(piece, cut)])
    count = len(cutters)
    before = BVHTree.FromPolygons([vertex.co.copy() for vertex in obj.data.vertices], [tuple(polygon.vertices) for polygon in obj.data.polygons])
    solver = subtracted(ctx, obj, cutter_objects(cutters, material))
    tidied(ctx, obj)
    slot = list(obj.data.materials).index(material)
    faces = marked_cut_faces(obj.data, before, slot)
    return {"cutters": count, "solver": solver, "cut_faces": faces, "finish": material.name}


def applied_material(piece, item):
    if item.get("oxide", "none") == "none":
        return None
    return glass_material(f"glass_{piece['glass']}_{item['oxide']}{item['share']:g}", piece["glass"], {item["oxide"]: item["share"]})


def part_tree(parts):
    verts, faces, offset = [], [], 0
    for part_verts, part_faces in parts:
        verts.extend(Vector(tuple(map(float, co))) for co in part_verts)
        faces.extend(tuple(index + offset for index in face) for face in part_faces)
        offset += len(part_verts)
    return BVHTree.FromPolygons(verts, faces)


def fused_applications(ctx, obj, piece):
    items = piece.get("applied", [])
    if not items:
        return None
    groups = []
    for item in items:
        material = applied_material(piece, item) or obj.data.materials[0]
        if material.name not in obj.data.materials:
            obj.data.materials.append(material)
        parts = applied_parts(piece, item)
        groups.append((list(obj.data.materials).index(material), parts, part_tree(parts)))
    every = [part for _, parts, _ in groups for part in parts]
    before = BVHTree.FromPolygons([vertex.co.copy() for vertex in obj.data.vertices], [tuple(polygon.vertices) for polygon in obj.data.polygons])
    subtracted(ctx, obj, cutter_objects(separated(every), obj.data.materials[0]), "UNION")
    tidied(ctx, obj)
    for polygon in obj.data.polygons:
        nearest = before.find_nearest(polygon.center)
        if nearest[0] is not None and nearest[3] <= UNCUT_DISTANCE:
            polygon.material_index = 0
            continue
        distances = [tree.find_nearest(polygon.center)[3] for _, _, tree in groups]
        polygon.material_index = groups[int(min(range(len(groups)), key=lambda index: distances[index] if distances[index] is not None else 1e9))][0]
    return {"items": len(items), "parts": len(every)}
