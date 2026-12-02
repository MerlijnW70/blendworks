"""A fixed ground cover scene and a digest of its result: per array a sha256 of its little-endian bytes after a fixed
sort, with counts and a few summary statistics, for the instance positions and attributes, the contact attribute and the
meadow fields, so a faster implementation can be checked bit for bit against the recorded output."""

import hashlib
import os

import bpy
import numpy

from blendworks_bridge.packs.modelling.stone_contact import FLAG

RECORD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "cover_record.json")
POINT_ATTRIBUTES = (("gc_transform", "FLOAT4X4", 16), ("gc_pick", "INT", 1), ("gc_card", "INT", 1), ("gc_tint", "FLOAT", 1), ("gc_key", "FLOAT", 1), ("gc_straw", "FLOAT", 1))
FIELDS = ("moisture", "soil_depth", "disturbance", "shade", "grazing")


def build(bridge, budget):
    """A hill with two flagged stones and a boulder obstacle, meadow fields, two cameras and the meadow preset under a
    budget small enough that the drawing factor is searched."""
    bridge.ok("heightfield", name="land", size=[40.0, 40.0], resolution=96, height=4.0, scale=18.0, octaves=4, seed=11)
    for name, location, radius in (("stone_a", [3.0, 2.0, 0.6], 0.9), ("stone_b", [-4.0, -3.0, 0.5], 0.7), ("boulder", [6.0, -5.0, 0.8], 1.4)):
        bridge.ok("add_primitive", type="ico_sphere", name=name, radius=radius, location=location, subdivisions=3)
        bridge.ok("transform", name=name, rotation=[20.0, 10.0, 35.0], scale=[1.2, 0.9, 0.6])
    for name in ("stone_a", "stone_b"):
        bpy.data.objects[name][FLAG] = True
    bridge.ok("add_camera", name="eye", location=[-12.0, -14.0, 3.0], target=[2.0, 2.0, 0.5], lens=30.0)
    bridge.ok("add_camera", name="side", location=[15.0, -2.0, 2.5], target=[0.0, 0.0, 0.5], lens=35.0)
    bridge.ok("meadow_fields", targets=["land"], seed=3, shade=["boulder"], obstacles=["boulder"])
    return bridge.ok("ground_cover", target="land", preset="meadow", cameras=["eye", "side"], near=20.0, view_only=True, budget=budget,
                     obstacles=["stone_a", "stone_b", "boulder"], seed=7)


def point_values(mesh, name, kind, width):
    attribute = mesh.attributes.get(name)
    if attribute is None:
        return None
    dtype = numpy.int32 if kind == "INT" else numpy.float32
    values = numpy.zeros(len(mesh.vertices) * width, dtype=dtype)
    attribute.data.foreach_get("value", values)
    return values


def recorded_arrays(reply):
    found = {}
    for name in reply["objects"]:
        mesh = bpy.data.objects[name].data
        points = numpy.zeros(len(mesh.vertices) * 3, dtype=numpy.float32)
        mesh.vertices.foreach_get("co", points)
        found[f"{name}/co"] = points
        for attribute, kind, width in POINT_ATTRIBUTES:
            values = point_values(mesh, attribute, kind, width)
            if values is not None:
                found[f"{name}/{attribute}"] = values
    land = bpy.data.objects["land"].data
    for name in (reply["contact"]["attribute"],) + FIELDS:
        if name and name in land.attributes:
            values = numpy.zeros(len(land.attributes[name].data), dtype=numpy.float32)
            land.attributes[name].data.foreach_get("value", values)
            found[f"land/{name}"] = values
    return found


def sorted_by_position(found):
    """Each points object's arrays in one fixed order: by position, x then y then z, ties by the original index."""
    ordered = dict(found)
    for key in [key for key in found if key.endswith("/co")]:
        name = key[: -len("/co")]
        points = found[key].reshape(-1, 3)
        order = numpy.lexsort((numpy.arange(len(points)), points[:, 2], points[:, 1], points[:, 0]))
        for other in [other for other in found if other.startswith(name + "/")]:
            values = found[other]
            ordered[other] = values.reshape(len(points), -1)[order].ravel()
    return ordered


def digest(found):
    entries = {}
    for key, values in sorted(sorted_by_position(found).items()):
        little = values.astype(values.dtype.newbyteorder("<"), copy=False)
        entries[key] = {
            "count": int(values.size),
            "dtype": str(values.dtype),
            "sha256": hashlib.sha256(little.tobytes()).hexdigest(),
            "sum": round(float(values.astype(numpy.float64).sum()), 3),
            "min": round(float(values.min()), 6) if values.size else None,
            "max": round(float(values.max()), 6) if values.size else None,
        }
    return entries
