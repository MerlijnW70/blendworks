import numpy

from ..cad.cad_check import plausibility
from ..cad.cad_scene import MATERIAL_PROPERTY, PART_PROPERTY, connections_of
from .organic_mesh_io import mesh_arrays, signed_volumes, soundness

SUMMARY = ("plausible", "findings", "warnings", "mass_kg", "contacts")


def part_meshes(root, replace=None):
    parts = sorted((obj for obj in root.children_recursive if obj.type == "MESH" and obj.get(PART_PROPERTY) is not None), key=lambda obj: obj.name)
    meshes, records = [], []
    for obj in parts:
        vertices, triangles = mesh_arrays(replace.get(obj.name, obj.data) if replace else obj.data)
        matrix = numpy.array(obj.matrix_world)
        world = vertices @ matrix[:3, :3].T + matrix[:3, 3]
        volumes = signed_volumes(world, triangles)
        volume = float(volumes.sum())
        centres = world[triangles].sum(axis=1) / 4.0
        centre = (volumes[:, None] * centres).sum(axis=0) / volume if abs(volume) > 0.0 else world.mean(axis=0)
        sound = soundness(world, triangles)
        records.append({"name": obj[PART_PROPERTY], "object": obj.name, "material": obj.get(MATERIAL_PROPERTY, "steel"), "valid": sound["closed"] and sound["inverted_shells"] == 0,
                        "volume": volume, "centre": [float(value) for value in centre]})
        meshes.append((world, triangles))
    return parts, records, meshes


def connections(parts):
    part_of = {obj.name: obj[PART_PROPERTY] for obj in parts}
    found = set()
    for obj in parts:
        for entry in connections_of(obj):
            other = part_of.get(entry["other"])
            if other is not None:
                found.add((*sorted((obj[PART_PROPERTY], other)), entry["kind"]))
    return [{"a": a, "b": b, "kind": kind} for a, b, kind in sorted(found)]


def build_check(root, replace=None):
    parts, records, meshes = part_meshes(root, replace)
    report = plausibility(records, meshes, connections(parts))
    return {key: report[key] for key in SUMMARY}
