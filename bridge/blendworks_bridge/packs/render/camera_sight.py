"""What a camera would see from a stand: rays against the terrain, the water and every object, dimmed by predicted cover."""

import math
from contextlib import contextmanager

import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ...core import world as world_state

SKY, GROUND, WATER, SUBJECT, OBJECT = range(5)
KIND_NAMES = ("sky", "ground", "water", "subject", "object")
COVER_PREFIX = "GroundCover"
CLEAR_ABOVE = 0.1
SURFACE_LIFT = 0.05
MAX_CAST_INSTANCES = 64
BOX_FACES = ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0))


def volume_only(obj):
    """Whether every material of the object only fills a volume (haze, mist, cloud boxes): rays pass through it."""
    materials = [slot.material for slot in obj.material_slots if slot.material is not None]
    if not materials:
        return False
    for material in materials:
        if not material.use_nodes:
            return False
        outputs = [node for node in material.node_tree.nodes if node.type == "OUTPUT_MATERIAL"]
        if not outputs or any(output.inputs["Surface"].is_linked or not output.inputs["Volume"].is_linked for output in outputs):
            return False
    return True


def see_through(scene):
    """Objects rays pass: grown ground cover (its dimming is predicted instead), volumes, and what renders hide."""
    return [obj for obj in scene.objects if obj.type in ("MESH", "CURVE", "FONT", "VOLUME")
            and (obj.name.startswith(COVER_PREFIX) or obj.hide_render or obj.type == "VOLUME" or volume_only(obj))]


def instance_boxes(depsgraph, skipped):
    """Objects that instance more than MAX_CAST_INSTANCES copies (a woodland, scattered trees, a crown of leaf
    clusters): a scene ray walks every instance one by one, so these stand in as the bounding boxes of their
    instances, as (names, {name: corners (n, 8, 3)})."""
    counts, boxes = {}, {}
    for instance in depsgraph.object_instances:
        if not instance.is_instance or instance.parent is None:
            continue
        parent = instance.parent.original.name
        if parent in skipped or instance.object.type != "MESH":
            continue
        counts[parent] = counts.get(parent, 0) + 1
        matrix = numpy.array(instance.matrix_world)
        corners = numpy.array([list(corner) for corner in instance.object.bound_box])
        boxes.setdefault(parent, []).append(corners @ matrix[:3, :3].T + matrix[:3, 3])
    heavy = sorted(name for name, count in counts.items() if count > MAX_CAST_INSTANCES)
    return heavy, {name: numpy.array(boxes[name]).reshape(-1, 8, 3) for name in heavy}


def box_tree(corners):
    if not len(corners):
        return None
    faces = [[8 * index + corner for corner in face] for index in range(len(corners)) for face in BOX_FACES]
    return BVHTree.FromPolygons(corners.reshape(-1, 3).tolist(), faces)


@contextmanager
def hidden(view_layer, objects):
    before = [(obj, obj.hide_viewport) for obj in objects]
    for obj, _ in before:
        obj.hide_viewport = True
    view_layer.update()
    try:
        yield
    finally:
        for obj, state in before:
            obj.hide_viewport = state
        view_layer.update()


class Sight:
    """Rays from a camera stand through the scene: what each first meets, how far, and how much cover lies before it."""

    def __init__(self, scene, view_layer, ground, subject, cover, boxes=None):
        boxes = boxes or {}
        others = [corners for name, corners in boxes.items() if name not in subject]
        parts = [corners for name, corners in boxes.items() if name in subject]
        self.scene = scene
        self.depsgraph = bpy.context.evaluated_depsgraph_get()
        self.ground = set(ground)
        self.subject = set(subject)
        self.liquids = {obj.name for obj in world_state.liquid_bodies(scene)}
        self.water = world_state.liquids().water(world_state.liquid_bodies(scene))
        self.cover = cover
        self.boxes = box_tree(numpy.concatenate(others) if others else numpy.zeros((0, 8, 3)))
        self.subject_boxes = box_tree(numpy.concatenate(parts) if parts else numpy.zeros((0, 8, 3)))
        self.trees = [(obj, BVHTree.FromObject(obj.evaluated_get(self.depsgraph), self.depsgraph)) for obj in
                      (bpy.data.objects[name] for name in ground)]

    def kind(self, obj):
        if obj is None:
            return SKY
        name = obj.original.name if obj.original is not None else obj.name
        if name in self.ground:
            return GROUND
        if name in self.liquids:
            return WATER
        if name in self.subject:
            return SUBJECT
        return OBJECT

    def cast(self, eye, rays, reach, cover=True):
        """Per ray: the kind of the first surface, its object name, its distance (reach for the sky) and the light the
        cover before it lets through."""
        origin = Vector(eye)
        kinds = numpy.zeros(len(rays), dtype=int)
        distances = numpy.full(len(rays), float(reach))
        names = [None] * len(rays)
        for index, ray in enumerate(rays.tolist()):
            hit, location, _, _, obj, _ = self.scene.ray_cast(self.depsgraph, origin, Vector(ray), distance=reach)
            if hit:
                kinds[index] = self.kind(obj)
                distances[index] = (location - origin).length
                names[index] = obj.original.name if obj.original is not None else obj.name
            box = self.box_hit(origin, Vector(ray), distances[index])
            if box is not None:
                kinds[index], distances[index], names[index] = box[1], box[0], None
        seen = self.transmission(eye, rays, distances) if cover else numpy.ones(len(rays))
        return kinds, names, distances, seen

    def box_hit(self, origin, ray, reach):
        """Distance to the nearest instance box along the ray and whether it is the subject's (SUBJECT or OBJECT), when
        one lies nearer than reach."""
        best = None
        for tree, kind in ((self.boxes, OBJECT), (self.subject_boxes, SUBJECT)):
            if tree is None:
                continue
            hit = tree.ray_cast(origin, ray, reach if best is None else best[0])
            if hit[0] is not None:
                best = (hit[3], kind)
        return best

    def tall_plants(self, frame, reach, line, target=None, span=None, shortest=0.0):
        if self.cover is None or self.cover.empty:
            return 0.0
        return self.cover.tall_plants(frame, reach, line, target, span, shortest)

    def transmission(self, eye, rays, distances, limit=None):
        if self.cover is None or self.cover.empty:
            return numpy.ones(len(rays))
        return numpy.exp(-self.cover.depth(numpy.asarray(eye, dtype=float), rays, distances, limit))

    def ground_at(self, x, y, top):
        """Height and unit normal of the ground straight under (x, y), or None off the ground."""
        best = None
        for obj, tree in self.trees:
            inverse = obj.matrix_world.inverted()
            origin = inverse @ Vector((x, y, top))
            direction = (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
            hit = tree.ray_cast(origin, direction)
            if hit[0] is not None:
                world = obj.matrix_world @ hit[0]
                normal = (obj.matrix_world.to_3x3().inverted().transposed() @ hit[1]).normalized()
                if best is None or world.z > best[0]:
                    best = (world.z, normal)
        return best

    def on_surfaces(self, points):
        """Points of a subject region lifted onto the ground or the water where they lie under it: what is seen of a
        region is its surfaces."""
        lifted = numpy.array(points, dtype=float)
        top = float(lifted[:, 2].max()) + 1000.0
        for index, point in enumerate(lifted.tolist()):
            ground = self.ground_at(point[0], point[1], top)
            surface = ground[0] if ground is not None else -math.inf
            if not self.water.empty:
                hit = self.water.tree.ray_cast(Vector((point[0], point[1], top)), Vector((0.0, 0.0, -1.0)))
                if hit[0] is not None:
                    surface = max(surface, hit[0].z)
            lifted[index, 2] = max(point[2], surface + SURFACE_LIFT)
        return lifted

    def footing(self, point, normal, eye_height, slope):
        """Why one cannot stand at point (too steep, under water, or something over it up to the eye), or None."""
        if math.degrees(math.acos(max(-1.0, min(1.0, normal.z)))) > slope:
            return "steep"
        if not self.water.empty and self.water.signed_depth(numpy.array([point]), 1.0)[0] >= 0.0:
            return "under_water"
        start = Vector((point[0], point[1], point[2] + CLEAR_ABOVE))
        height = max(eye_height - CLEAR_ABOVE, 1e-3)
        hit = self.scene.ray_cast(self.depsgraph, start, Vector((0.0, 0.0, 1.0)), distance=height)
        return "covered" if hit[0] or self.box_hit(start, Vector((0.0, 0.0, 1.0)), height) is not None else None

    def visible(self, eye, points, centre=None, radius=0.0):
        """Per point: whether the line from eye reaches it (it meets the subject, nothing stands before it, or, for a
        subject given as a centre and radius, the first thing it meets lies within radius of the centre), times the
        light the cover before that first meeting lets through."""
        eye = numpy.asarray(eye, dtype=float)
        offsets = numpy.asarray(points, dtype=float) - eye
        lengths = numpy.linalg.norm(offsets, axis=1)
        rays = offsets / numpy.maximum(lengths[:, None], 1e-9)
        clear = numpy.zeros(len(points))
        reached = lengths.copy()
        origin = Vector(eye)
        for index, (ray, length) in enumerate(zip(rays.tolist(), lengths.tolist())):
            hit, location, _, _, obj, _ = self.scene.ray_cast(self.depsgraph, origin, Vector(ray), distance=length)
            first = (location - origin).length if hit else length
            kind = self.kind(obj) if hit else SKY
            box = self.box_hit(origin, Vector(ray), length)
            if box is not None and box[0] < first:
                hit, first, kind = True, box[0], box[1]
            near = centre is not None and numpy.linalg.norm(eye + numpy.asarray(ray) * first - centre) <= radius
            if not hit or kind == SUBJECT or near or first > 0.95 * length:
                clear[index] = 1.0
                reached[index] = first
        return clear * self.transmission(eye, rays, reached)
