import json
import math

import bpy
import numpy
from mathutils import Vector

from ...core.errors import bad_args
from ...core.util import link_object
from ..products.wood_joinery_records import record

ROOT_PROPERTY = "blendworks_cad"
PART_PROPERTY = "cad_part"
MATERIAL_PROPERTY = "cad_material"
CONNECTIONS_PROPERTY = "cad_connections"
FINISH_KIND_PROPERTY = "cad_finish"
FINISH_INTENT_PROPERTY = "cad_finish_intent"
SHARP_ANGLE = 30.0


def cad_root(name):
    obj = bpy.data.objects.get(name)
    if obj is None:
        return None
    if obj.get(ROOT_PROPERTY) is None:
        raise bad_args(f"an object named {name} already exists and is not a CAD build; give another name")
    return obj


def remove_build(root):
    meshes = []
    for obj in [root] + list(root.children_recursive):
        if obj.type == "MESH" and obj.data.users == 1:
            meshes.append(obj.data)
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in meshes:
        bpy.data.meshes.remove(mesh)


def part_object_name(root_name, part):
    return f"{root_name}_{part}"


def free_names(root_name, records):
    taken = [part_object_name(root_name, entry["name"]) for entry in records if part_object_name(root_name, entry["name"]) in bpy.data.objects]
    if taken:
        raise bad_args(f"objects named {', '.join(taken[:5])} already exist outside this build; give the build another name")


def mesh_from(name, vertices, triangles):
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(vertices))
    mesh.vertices.foreach_set("co", numpy.ascontiguousarray(vertices, dtype=numpy.float32).reshape(-1))
    count = len(triangles)
    mesh.loops.add(count * 3)
    mesh.loops.foreach_set("vertex_index", numpy.ascontiguousarray(triangles, dtype=numpy.int32).reshape(-1))
    mesh.polygons.add(count)
    mesh.polygons.foreach_set("loop_start", numpy.arange(0, count * 3, 3, dtype=numpy.int32))
    mesh.update(calc_edges=True)
    mesh.validate(clean_customdata=False)
    mesh.polygons.foreach_set("use_smooth", numpy.ones(len(mesh.polygons), dtype=bool))
    mesh.set_sharp_from_angle(angle=math.radians(SHARP_ANGLE))
    return mesh


def part_objects(ctx, root, records, meshes):
    objects = {}
    for entry, (vertices, triangles) in zip(records, meshes):
        name = part_object_name(root.name, entry["name"])
        obj = link_object(ctx, name, mesh_from(name, vertices, triangles))
        obj.parent = root
        obj[PART_PROPERTY] = entry["name"]
        obj["part"] = entry["name"]
        obj[MATERIAL_PROPERTY] = entry["material"]
        objects[entry["name"]] = obj
    return objects


def contact_point(a, b):
    low = numpy.maximum(numpy.min([Vector(corner) for corner in a.bound_box], axis=0), numpy.min([Vector(corner) for corner in b.bound_box], axis=0))
    high = numpy.minimum(numpy.max([Vector(corner) for corner in a.bound_box], axis=0), numpy.max([Vector(corner) for corner in b.bound_box], axis=0))
    middle = (low + high) / 2.0
    return [float(value) for value in a.matrix_world @ Vector(middle)]


def record_connections(objects, connections):
    lines = {name: [] for name in objects}
    for entry in connections:
        a, b = objects[entry["a"]], objects[entry["b"]]
        lines[entry["a"]].append(f"{entry['kind']}>{b.name}")
        lines[entry["b"]].append(f"{entry['kind']}>{a.name}")
        record(a, b, {"kind": entry["kind"], "mouth": contact_point(a, b), "radius": 0.0})
    for name, obj in objects.items():
        obj[CONNECTIONS_PROPERTY] = ";".join(lines[name])


def record_finishes(objects, finishes):
    listed = {}
    for part, entry in finishes.items():
        obj = objects[part]
        obj[FINISH_KIND_PROPERTY] = entry["kind"]
        obj[FINISH_INTENT_PROPERTY] = entry["intent"]
        listed[obj.name] = {"part": part, **entry}
    return listed


def build_root(ctx, name, location, summary):
    root = link_object(ctx, name, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.1
    root[ROOT_PROPERTY] = json.dumps(summary)
    root["family"] = name
    root.location = Vector(location)
    return root


def connections_of(obj):
    found = []
    for entry in str(obj.get(CONNECTIONS_PROPERTY, "")).split(";"):
        if ">" in entry:
            kind, other = entry.split(">", 1)
            found.append({"kind": kind, "other": other})
    return found
