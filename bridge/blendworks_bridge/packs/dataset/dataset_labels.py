import bpy
import numpy as np

from .dataset_files import rle
from .limits_dataset import SURFACE_POINTS

CORNER_SIGNS = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], dtype=np.float64)


def box_of(mask):
    rows = np.flatnonzero(mask.any(axis=1))
    columns = np.flatnonzero(mask.any(axis=0))
    return [int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1]


def oriented(points, frame):
    rotation = frame[:3, :3] / np.maximum(np.linalg.norm(frame[:3, :3], axis=0), 1e-12)
    local = (points - frame[:3, 3]) @ rotation
    low, high = local.min(axis=0), local.max(axis=0)
    corners = (low + CORNER_SIGNS * (high - low)) @ rotation.T + frame[:3, 3]
    centre = (0.5 * (low + high)) @ rotation.T + frame[:3, 3]
    return {"centre": centre.round(6).tolist(), "size": (high - low).round(6).tolist(), "rotation": rotation.round(9).tolist(), "corners": corners.round(6).tolist()}


def carrier_corners(carrier, slot=None):
    low, high = carrier.shape.bounds(slot)
    return carrier.world(low + CORNER_SIGNS * (high - low))


class SurfaceSamples:
    def __init__(self):
        self.cache = {}

    def of(self, carrier):
        key = id(carrier.shape)
        if key not in self.cache:
            self.cache[key] = carrier.shape.samples(SURFACE_POINTS, len(self.cache) + 1)
        points, normals, slots = self.cache[key]
        world = carrier.world(points)
        turned = normals @ np.linalg.inv(carrier.matrix[:3, :3])
        turned /= np.maximum(np.linalg.norm(turned, axis=1, keepdims=True), 1e-12)
        return world, turned, slots


def visible_fraction(view, mask, points, normals):
    if len(points) == 0:
        return None
    facing = np.einsum("ij,ij->i", normals, points - view.centre) < 0.0
    chosen = facing if facing.any() else np.ones(len(points), dtype=bool)
    pixels, z = view.project(points[chosen])
    height, width = mask.shape
    columns, rows = np.floor(pixels[:, 0]).astype(np.int64), np.floor(pixels[:, 1]).astype(np.int64)
    inside = (z > 0.0) & (columns >= 0) & (columns < width) & (rows >= 0) & (rows < height)
    seen = np.zeros(len(columns), dtype=bool)
    seen[inside] = mask[rows[inside], columns[inside]]
    return round(float(seen.mean()), 4)


class FrameLabels:
    def __init__(self, registry, catalog, resolved, view):
        self.registry = registry
        self.catalog = catalog
        self.view = view
        self.distance = resolved.distance
        shape = resolved.part.shape
        self.part_mask = np.zeros(shape, dtype=np.uint16)
        self.object_mask = np.zeros(shape, dtype=np.uint16)
        self.class_mask = np.zeros(shape, dtype=np.uint16)
        self.local = {}
        for local, (index, slot) in enumerate(resolved.keys):
            carrier = catalog.carriers[index]
            part = registry.part_id(carrier, slot)
            self.local[part] = (index, slot)
            where = resolved.part == local
            self.part_mask[where] = part
            obj = registry.part_by_id(part)["object"]
            self.object_mask[where] = obj
            self.class_mask[where] = registry.objects[obj - 1]["class_id"]

    def parts(self, samples):
        out = []
        for part in sorted(self.local):
            index, slot = self.local[part]
            carrier = self.catalog.carriers[index]
            mask = self.part_mask == part
            points, normals, slots = samples.of(carrier)
            chosen = slots == slot
            out.append({"id": part, "object": self.registry.part_by_id(part)["object"], "class_id": self.registry.part_by_id(part)["class_id"],
                        "pixels": int(mask.sum()), "box": box_of(mask), "visible_fraction": visible_fraction(self.view, self.part_mask == part, points[chosen], normals[chosen]),
                        "surface_distance": surface_distance(self.distance[mask]),
                        "obb": oriented(carrier_corners(carrier, slot), carrier.matrix), "rle": rle(mask)})
        return out

    def objects(self, samples, members):
        out = []
        for obj in sorted(set(int(value) for value in np.unique(self.object_mask)) - {0}):
            entry = self.registry.objects[obj - 1]
            mask = self.object_mask == obj
            carriers = [self.catalog.carriers[index] for index in members[entry["key"]]]
            gathered = [samples.of(carrier) for carrier in carriers]
            points = np.concatenate([item[0] for item in gathered])
            normals = np.concatenate([item[1] for item in gathered])
            out.append({"id": obj, "class_id": entry["class_id"], "pixels": int(mask.sum()), "box": box_of(mask),
                        "visible_fraction": visible_fraction(self.view, mask, points, normals), "obb": oriented(np.concatenate([carrier_corners(c) for c in carriers]), frame_of(entry, carriers)),
                        "rle": rle(mask)})
        return out


def surface_distance(distances):
    finite = distances[np.isfinite(distances)]
    return round(float(finite.max()), 6) if len(finite) else None


def frame_of(entry, carriers):
    head = bpy.data.objects.get(entry["name"]) if "instance_of" not in entry else None
    if head is not None:
        return np.array(head.matrix_world, dtype=np.float64)
    return carriers[0].matrix


def members_of(catalog):
    members = {}
    for index, carrier in enumerate(catalog.carriers):
        if carrier.labelled:
            members.setdefault(carrier.object_key, []).append(index)
    return members
