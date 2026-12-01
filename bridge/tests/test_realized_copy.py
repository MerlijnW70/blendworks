import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from mathutils import Matrix

from harness import run

from blendworks_bridge.core.meshdata import MeshData
from blendworks_bridge.packs.modelling import realized

POSITION_TOLERANCE = 1e-5


def merged_by_meshdata(mesh, matrices):
    data = MeshData.from_mesh(mesh)
    total = MeshData()
    for matrix in matrices:
        total.append(data, matrix)
    result = bpy.data.meshes.new("by_meshdata")
    total.to_mesh(result)
    return result


def arrays(mesh):
    def get(collection, field, count, kind, width=1):
        values = numpy.empty(count * width, dtype=kind)
        collection.foreach_get(field, values)
        return values.reshape(count, width) if width > 1 else values
    return {
        "co": get(mesh.vertices, "co", len(mesh.vertices), numpy.float32, 3),
        "corners": get(mesh.loops, "vertex_index", len(mesh.loops), numpy.int32),
        "starts": get(mesh.polygons, "loop_start", len(mesh.polygons), numpy.int32),
        "edges": get(mesh.edges, "vertices", len(mesh.edges), numpy.int32, 2),
        "sharp": get(mesh.edges, "use_edge_sharp", len(mesh.edges), numpy.bool_),
        "materials": get(mesh.polygons, "material_index", len(mesh.polygons), numpy.int32),
        "smooth": get(mesh.polygons, "use_smooth", len(mesh.polygons), numpy.bool_),
        "uv": get(mesh.uv_layers[0].uv, "vector", len(mesh.loops), numpy.float32, 2) if mesh.uv_layers else None,
    }


def stone(bridge):
    bridge.ok("add_primitive", type="ico_sphere", name="Stone", radius=0.5, subdivisions=3)
    mesh = bpy.data.objects["Stone"].data
    mesh.polygons.foreach_set("material_index", [index % 3 for index in range(len(mesh.polygons))])
    mesh.polygons.foreach_set("use_smooth", [index % 2 == 0 for index in range(len(mesh.polygons))])
    mesh.edges.foreach_set("use_edge_sharp", [index % 7 == 0 for index in range(len(mesh.edges))])
    mesh.update()
    return mesh


def placements():
    found = []
    for index in range(40):
        turn = Matrix.Rotation(0.37 * index, 4, "Z") @ Matrix.Rotation(0.11 * index, 4, "X")
        scale = Matrix.Diagonal((1.0 + 0.01 * index, 0.9, -1.0 if index % 5 == 0 else 1.1, 1.0))
        found.append(Matrix.Translation((3.0 * math.cos(index), 2.0 * index, 0.1 * index)) @ turn @ scale)
    return found


def test_the_array_merge_equals_the_face_by_face_merge(bridge):
    mesh = stone(bridge)
    matrices = placements()
    expected = arrays(merged_by_meshdata(mesh, matrices))
    found = arrays(realized.fill(bpy.data.meshes.new("by_arrays"), realized.Source(mesh), matrices))
    for key in ("corners", "starts", "edges", "sharp", "materials", "smooth", "uv"):
        assert numpy.array_equal(expected[key], found[key]), key
    deviation = numpy.abs(expected["co"] - found["co"])
    assert deviation.max() <= POSITION_TOLERANCE, deviation.max()
    assert expected["sharp"].sum() > 0 and len(found["starts"]) == 40 * len(mesh.polygons)


def test_loose_edges_and_a_mesh_without_uvs_are_kept(bridge):
    mesh = bpy.data.meshes.new("Wire")
    mesh.from_pydata([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (3.0, 0.0, 0.0)], [(2, 3)], [(0, 1, 2)])
    matrices = placements()[:3]
    expected = arrays(merged_by_meshdata(mesh, matrices))
    found = arrays(realized.fill(bpy.data.meshes.new("by_arrays"), realized.Source(mesh), matrices))
    assert found["uv"] is None and expected["uv"] is None
    assert numpy.array_equal(expected["edges"], found["edges"]) and numpy.array_equal(expected["corners"], found["corners"])


run(globals())
