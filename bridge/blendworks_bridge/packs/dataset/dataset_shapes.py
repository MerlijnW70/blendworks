import numpy as np
from mathutils.bvhtree import BVHTree

from .dataset_meta import SOURCES

GEOMETRY = {"MESH", "CURVE", "SURFACE", "FONT", "META"}
SPLIT_BASE = 64


class Shape:
    def __init__(self, vertices, triangles, triangle_materials, split=None):
        self.vertices = vertices
        self.triangles = triangles
        self.split = split
        self.triangle_materials = triangle_materials
        self.tree = None
        corners = vertices[triangles] if len(triangles) else np.zeros((0, 3, 3))
        cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]) if len(triangles) else np.zeros((0, 3))
        self.areas = 0.5 * np.linalg.norm(cross, axis=1)
        lengths = np.where(self.areas > 0.0, 2.0 * self.areas, 1.0)[:, None]
        self.normals = cross / lengths

    @property
    def empty(self):
        return len(self.triangles) == 0

    def slots(self):
        return sorted(set(int(slot) for slot in self.triangle_materials))

    def bounds(self, slot=None):
        chosen = self.triangles if slot is None else self.triangles[self.triangle_materials == slot]
        points = self.vertices[np.unique(chosen)] if len(chosen) else self.vertices
        if len(points) == 0:
            return np.zeros(3), np.zeros(3)
        return points.min(axis=0), points.max(axis=0)

    def nearest(self, point):
        if self.tree is None:
            self.tree = BVHTree.FromPolygons(self.vertices.tolist(), self.triangles.tolist(), all_triangles=True)
        location, _normal, index, distance = self.tree.find_nearest(point)
        if index is None:
            return None, None
        return distance, int(self.triangle_materials[index])

    def samples(self, count, seed):
        rng = np.random.default_rng(seed)
        if self.empty or self.areas.sum() <= 0.0:
            return np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0, dtype=np.int32)
        chosen = rng.choice(len(self.triangles), size=count, p=self.areas / self.areas.sum())
        u, v = rng.random(count), rng.random(count)
        flip = u + v > 1.0
        u, v = np.where(flip, 1.0 - u, u), np.where(flip, 1.0 - v, v)
        corners = self.vertices[self.triangles[chosen]]
        points = corners[:, 0] + u[:, None] * (corners[:, 1] - corners[:, 0]) + v[:, None] * (corners[:, 2] - corners[:, 0])
        return points, self.normals[chosen], self.triangle_materials[chosen].astype(np.int32)


def read_mesh(mesh, original=None):
    mesh.calc_loop_triangles()
    vertices = np.empty(len(mesh.vertices) * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", vertices)
    triangles = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
    mesh.loop_triangles.foreach_get("vertices", triangles)
    materials = np.empty(len(mesh.loop_triangles), dtype=np.int64)
    mesh.loop_triangles.foreach_get("material_index", materials)
    vertices, triangles = vertices.reshape(-1, 3), triangles.reshape(-1, 3)
    split, codes = face_split(mesh)
    if split is not None:
        polygons = np.empty(len(mesh.loop_triangles), dtype=np.int64)
        mesh.loop_triangles.foreach_get("polygon_index", polygons)
        materials = materials * SPLIT_BASE + codes[polygons]
    else:
        split, codes = skeleton_split(original, vertices, triangles)
        if split is not None:
            materials = materials * SPLIT_BASE + codes
    return Shape(vertices, triangles, materials, split)


def face_split(mesh):
    for rule in SOURCES.get("splits", ()):
        attribute = mesh.attributes.get(rule["attribute"])
        if attribute is None or attribute.domain != "FACE" or len(attribute.data) != len(mesh.polygons):
            continue
        values = np.empty(len(attribute.data), dtype=bool if attribute.data_type == "BOOLEAN" else np.int32)
        attribute.data.foreach_get("value", values)
        return rule, np.clip(values.astype(np.int64), 0, SPLIT_BASE - 1)
    return None, None


def skeleton_record(original, rule):
    if original is None or original.get(rule["key"]) is None:
        return None
    value = original[rule["key"]]
    value = value.to_dict() if hasattr(value, "to_dict") else value
    return value if isinstance(value, dict) and rule["positions"] in value and rule["parents"] in value else None


def skeleton_split(original, vertices, triangles):
    for rule in SOURCES.get("skeletons", ()):
        record = skeleton_record(original, rule)
        if record is None or len(triangles) == 0:
            continue
        nodes = np.asarray(record[rule["positions"]], dtype=np.float64).reshape(-1, 3)
        parents = np.asarray(record[rule["parents"]], dtype=np.int64)
        codes = skeleton_codes(rule, record, len(nodes))
        children = np.flatnonzero((parents >= 0) & (parents < len(nodes)))
        if len(children) == 0:
            continue
        centres = vertices[triangles].mean(axis=1)
        nearest = nearest_segments(centres, nodes[parents[children]], nodes[children])
        names = {str(code): name for code, name in codes[1].items()}
        return {"names": names}, codes[0][children[nearest]]
    return None, None


def skeleton_codes(rule, record, count):
    orders = np.asarray(record.get(rule["order"], [0] * count), dtype=np.int64)
    kinds = np.asarray(record.get(rule["kind"], [0] * count), dtype=np.int64)
    names = sorted(set(rule["names"].values()) | {rule["deeper"]} | set(rule["kind_names"].values()))
    code_of = {name: index for index, name in enumerate(names)}
    labels = [rule["kind_names"].get(str(kind)) or rule["names"].get(str(order), rule["deeper"]) for order, kind in zip(orders, kinds)]
    return np.array([code_of[label] for label in labels], dtype=np.int64), {index: name for name, index in code_of.items()}


def nearest_segments(points, starts, ends, chunk=1024):
    spans = ends - starts
    lengths = np.maximum((spans * spans).sum(axis=1), 1e-18)
    out = np.empty(len(points), dtype=np.int64)
    for begin in range(0, len(points), chunk):
        block = points[begin:begin + chunk]
        offsets = block[:, None, :] - starts[None, :, :]
        t = np.clip((offsets * spans[None]).sum(axis=2) / lengths[None], 0.0, 1.0)
        gaps = offsets - t[..., None] * spans[None]
        out[begin:begin + chunk] = np.argmin((gaps * gaps).sum(axis=2), axis=1)
    return out


def slot_material(slot, shape):
    return slot // SPLIT_BASE if shape.split is not None else slot


def slot_split(slot, shape):
    return shape.split["names"].get(str(slot % SPLIT_BASE)) if shape.split is not None else None


def shape_of(evaluated, original=None):
    if evaluated.type == "MESH":
        return read_mesh(evaluated.data, original)
    mesh = evaluated.to_mesh()
    try:
        return read_mesh(mesh, original) if mesh is not None else Shape(np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), np.zeros(0, dtype=np.int64))
    finally:
        evaluated.to_mesh_clear()


def material_names(evaluated):
    names = [slot.material.name if slot.material is not None else None for slot in evaluated.material_slots]
    return names or [None]


def displaced(material):
    if material is None or material.node_tree is None or material.displacement_method == "BUMP":
        return False
    return any(node.type == "OUTPUT_MATERIAL" and node.inputs["Displacement"].is_linked for node in material.node_tree.nodes)
