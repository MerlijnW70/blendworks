import math

import bpy
from mathutils import Matrix, Vector

from .block_cavities import bank_matrix
from .engine_supports import prune_unsupported

from .mesh_kit import box, boolean, transformed

CAP_TOLERANCE = 2e-5
CAP_ALIGNMENT = 0.999
REACH = 5.0
AXIS_OFFSET = 0.0004


def half_space(point, normal):
    normal = Vector(normal).normalized()
    rotation = Vector((0.0, 0.0, 1.0)).rotation_difference(normal).to_matrix().to_4x4()
    bm = box((-REACH, -REACH, 0.0), (REACH, REACH, REACH))
    return transformed(bm, Matrix.Translation(point) @ rotation)


def cap_faces(obj, point, normal):
    inverse = obj.matrix_world.inverted()
    local_point = inverse @ Vector(point)
    local_normal = (obj.matrix_world.to_3x3().transposed() @ Vector(normal)).normalized()
    return [polygon.index for polygon in obj.data.polygons
            if polygon.normal.dot(local_normal) > CAP_ALIGNMENT and abs((polygon.center - local_point).dot(local_normal)) < CAP_TOLERANCE]


def material_slot(obj, material):
    for index, slot in enumerate(obj.data.materials):
        if slot is not None and slot.name == material.name:
            return index
    obj.data.materials.append(material)
    return len(obj.data.materials) - 1


def cut_away(ctx, objects, point, normal, material, cut=True):
    ctx.view_layer.update()
    capped, removed = {}, []
    for obj in objects:
        if obj.type != "MESH":
            continue
        side = sides(obj, point, normal)
        if side > 0:
            removed.append(obj.name)
            bpy.data.objects.remove(obj)
            continue
        if side < 0 or not cut:
            continue
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        local = obj.matrix_world.inverted()
        local_point = local @ Vector(point)
        local_normal = (obj.matrix_world.to_3x3().transposed() @ Vector(normal)).normalized()
        boolean(ctx, obj, [half_space(local_point, local_normal)], "DIFFERENCE")
        faces = cap_faces(obj, point, normal)
        if material is not None and faces:
            if not obj.data.materials:
                obj.data.materials.append(None)
            slot = material_slot(obj, material)
            for index in faces:
                obj.data.polygons[index].material_index = slot
        capped[obj.name] = len(faces)
    return capped, removed


def sides(obj, point, normal):
    normal = Vector(normal).normalized()
    distances = [(obj.matrix_world @ Vector(corner) - Vector(point)).dot(normal) for corner in obj.bound_box]
    if min(distances) >= 0.0:
        return 1
    if max(distances) <= 0.0:
        return -1
    return 0


def cut_material(name, color):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Roughness"].default_value = 0.45
    return material


BOTTOM_HOUSINGS = ("block", "main_cap", "oil_pan", "timing_cover", "gasket_pan")
TOP_HOUSINGS = ("head", "cam_cap", "cam_cover", "gasket_head")
TOP_MOVERS = ("valve", "bucket", "retainer", "spring", "camshaft")
TIMING_MOVERS = ("chain", "sprocket")


def head_plane(engine, bank):
    design = engine.design
    side = engine.sides[bank]["intake"]
    angle = math.radians(design.valve_angle)
    matrix = engine.root.matrix_world @ bank_matrix(design.bank_angles()[bank])
    u, w = side.along(design, 0.0)
    normal = (matrix.to_3x3() @ Vector((0.0, -side.sign * math.cos(angle), math.sin(angle)))).normalized()
    point = matrix @ Vector((0.0, u, w)) + normal * AXIS_OFFSET
    return point, normal


def section_engine(ctx, engine, material):
    pick = lambda roles, bank=None: [obj for key, obj in engine.parts.items() if engine.roles[key] in roles and (bank is None or engine.banks[key] == bank)]
    removed = []
    origin = engine.root.matrix_world.translation
    capped, gone = cut_away(ctx, pick(BOTTOM_HOUSINGS), origin, (0.0, -1.0, 0.0), material)
    removed += gone
    for bank in range(engine.design.banks):
        point, normal = head_plane(engine, bank)
        more, gone = cut_away(ctx, pick(TOP_HOUSINGS, bank), point, normal, material)
        capped.update(more)
        removed += gone
        removed += cut_away(ctx, pick(TOP_MOVERS, bank), point, normal, material, cut=False)[1]
    engine.drop(removed)
    moving = {obj.name for obj, _ in engine.movers}
    loose = [obj for key, obj in engine.parts.items() if obj.name not in moving and engine.roles[key] not in BOTTOM_HOUSINGS + TOP_HOUSINGS + ("bolt", "washer")]
    removed += cut_away(ctx, loose, origin, (0.0, -1.0, 0.0), material, cut=False)[1]
    engine.drop(removed)
    timing = [obj for key, obj in engine.parts.items() if engine.roles[key] in TIMING_MOVERS]
    removed += cut_away(ctx, timing, origin, (0.0, -1.0, 0.0), material, cut=False)[1]
    engine.drop(removed)
    removed += prune_unsupported(engine)
    removed += loose_fasteners(engine, capped)
    engine.drop(removed)
    return capped, removed


def plane_of(engine, key):
    if engine.roles[key] in TOP_HOUSINGS:
        return head_plane(engine, engine.banks[key])
    return engine.root.matrix_world.translation, Vector((0.0, -1.0, 0.0))


def loose_fasteners(engine, capped):
    removed = []
    for key, hosts in list(engine.hosts.items()):
        if key not in engine.parts:
            continue
        obj = engine.parts[key]
        gone = any(host not in engine.parts for host in hosts)
        for host in hosts:
            if gone or host not in engine.parts or engine.parts[host].name not in capped:
                continue
            point, normal = plane_of(engine, host)
            gone = (obj.matrix_world.translation - Vector(point)).dot(Vector(normal)) > 0.0
        if gone:
            removed.append(obj.name)
            bpy.data.objects.remove(obj)
    return removed
