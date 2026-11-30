"""Rays inside a house: one BVH of the house and what stands near it (walls, slabs, joinery, furniture, hedges,
trees, the houses around), leaving out grass instances and far land, so daylight measurement stays quick however much
landscape lies outside; glazing is passed by its transmittance."""

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

MAX_LAYERS = 24
NUDGE = 1e-4
GLASS_PASS = 0.5
CARD_OPENING = 0.6
MARGIN = 40.0
MOST_TRIANGLES = 300_000
LARGEST_SPAN = 200.0
SKIPPED = ("_sun_specks",)


def glazing_transmittance(material):
    """Share of light a surface lets through: glass by its Fresnel loss, alpha-cut foliage cards by the open share of
    a card, anything else none (None)."""
    if material is None or material.node_tree is None:
        return None
    for node in material.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED" and (node.inputs["Alpha"].is_linked or node.inputs["Alpha"].default_value < 1.0):
            return CARD_OPENING
    for node in material.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED" and not node.inputs["Transmission Weight"].is_linked:
            if node.inputs["Transmission Weight"].default_value >= GLASS_PASS:
                ior = node.inputs["IOR"].default_value
                reflect = ((ior - 1.0) / (ior + 1.0)) ** 2
                return (1.0 - reflect) ** 2
    return None


def house_bounds(record, margin=None):
    points = [point for room in record["rooms"].values() for point in room["plan"]]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    top = record["height"] + record.get("slab", 0.2)
    margin = MARGIN if margin is None else margin
    return (min(xs) - margin, min(ys) - margin, -margin), (max(xs) + margin, max(ys) + margin, top + margin)


def overlaps(obj, low, high, largest=None):
    """An object near the house, not one that surrounds it: sky domes, cloud sheets and distant land span far more
    than a garden and are left out, the rays escaping through them as to the sky."""
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    span = max(max(c[axis] for c in corners) - min(c[axis] for c in corners) for axis in range(3))
    if span > (LARGEST_SPAN if largest is None else largest):
        return False
    return all(min(c[axis] for c in corners) <= high[axis] and max(c[axis] for c in corners) >= low[axis] for axis in range(3))


def volume_only(obj):
    """An object whose materials only fill a volume (haze, mist, a sun beam) and have no surface to stop a ray."""
    materials = [slot.material for slot in obj.material_slots if slot.material is not None]
    if not materials:
        return False
    for material in materials:
        if material.node_tree is None:
            return False
        outputs = [node for node in material.node_tree.nodes if node.type == "OUTPUT_MATERIAL"]
        if any(node.inputs["Surface"].is_linked for node in outputs) or not any(node.inputs["Volume"].is_linked for node in outputs):
            return False
    return True


class Tracer:
    """The house's meshes in world space with the material of every triangle."""

    def __init__(self, ctx, record):
        low, high = house_bounds(record)
        depsgraph = ctx.depsgraph()
        vertices, triangles, materials = [], [], []
        for obj in ctx.scene.objects:
            if (obj.type != "MESH" or any(part in obj.name for part in SKIPPED) or not obj.visible_get() or not overlaps(obj, low, high)
                    or volume_only(obj)):
                continue
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            if len(mesh.polygons) > MOST_TRIANGLES:
                evaluated.to_mesh_clear()
                continue
            try:
                matrix = obj.matrix_world
                start = len(vertices)
                vertices.extend(matrix @ vertex.co for vertex in mesh.vertices)
                slots = [slot.material for slot in obj.material_slots]
                mesh.calc_loop_triangles()
                for triangle in mesh.loop_triangles:
                    triangles.append([start + index for index in triangle.vertices])
                    index = triangle.material_index
                    materials.append(slots[min(index, len(slots) - 1)] if slots else None)
            finally:
                evaluated.to_mesh_clear()
        self.tree = BVHTree.FromPolygons(vertices, triangles) if triangles else None
        self.passing = [glazing_transmittance(material) for material in materials]
        self.materials = materials

    def near_surface(self, point, distance):
        return self.tree is not None and self.tree.find_nearest(Vector(point), distance)[0] is not None

    def material_at(self, origin, direction):
        """The material of the first surface a ray meets past any glazing and where it meets it, or Nones when it escapes."""
        escaped, _, location = self.trace(origin, direction)
        if escaped or location is None:
            return None, None
        _, _, index, _ = self.tree.ray_cast(location - Vector(direction) * NUDGE * 10.0, Vector(direction))
        return (None if index is None else self.materials[index]), location

    def trace(self, origin, direction):
        """Follow a ray through glazing: (escaped, transmittance, hit point or None)."""
        carried = 1.0
        point = Vector(origin)
        direction = Vector(direction)
        for _ in range(MAX_LAYERS):
            location, _, index, _ = self.tree.ray_cast(point, direction) if self.tree else (None, None, None, None)
            if location is None:
                return True, carried, None
            passing = self.passing[index]
            if passing is None:
                return False, carried, location
            carried *= passing
            point = location + direction * NUDGE
        return False, carried, None


def tracer(ctx, record):
    bpy.context.view_layer.update()
    return Tracer(ctx, record)
