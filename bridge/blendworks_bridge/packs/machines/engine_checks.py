import bmesh
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .engine_pose import pose_engine

PENETRATION = 0.00015
RAYS = (Vector((0.5773, 0.5774, 0.5773)).normalized(), Vector((-0.31, 0.83, -0.46)).normalized(), Vector((0.72, -0.21, -0.66)).normalized())
STEP = 1e-6
MAX_CROSSINGS = 64


class Shape:
    def __init__(self, obj):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.transform(obj.matrix_world)
        bm.normal_update()
        self.name = obj.name
        self.tree = BVHTree.FromBMesh(bm)
        self.points = [vert.co.copy() for vert in bm.verts]
        coordinates = numpy.array([tuple(point) for point in self.points])
        self.low, self.high = coordinates.min(axis=0), coordinates.max(axis=0)
        bm.free()

    def touches_box(self, other, margin=PENETRATION):
        return bool(numpy.all(self.low <= other.high + margin) and numpy.all(other.low <= self.high + margin))

    def crossings(self, point, direction):
        count = 0
        origin = point.copy()
        for _ in range(MAX_CROSSINGS):
            hit = self.tree.ray_cast(origin, direction)
            if hit[0] is None:
                break
            count += 1
            origin = hit[0] + direction * STEP
        return count

    def contains(self, point):
        return all(self.crossings(point, direction) % 2 == 1 for direction in RAYS)

    def depth_inside(self, other):
        deepest = 0.0
        for point in self.points:
            if not (numpy.all(other.low <= tuple(point)) and numpy.all(tuple(point) <= other.high)):
                continue
            found = other.tree.find_nearest(point)
            if found[0] is None or found[3] <= deepest or not other.contains(point):
                continue
            deepest = found[3]
        return deepest


def penetration(first, second):
    if not first.touches_box(second) or not first.tree.overlap(second.tree):
        return 0.0
    return max(first.depth_inside(second), second.depth_inside(first))


def shapes(ctx, objects):
    ctx.view_layer.update()
    return {obj.name: Shape(obj) for obj in objects if obj.type == "MESH" and len(obj.data.polygons) > 0}


def exempt(engine, first, second):
    keys = {obj.name: key for key, obj in engine.parts.items()}
    a, b = keys.get(first), keys.get(second)
    return (a is not None and b in engine.hosts.get(a, ())) or (b is not None and a in engine.hosts.get(b, ()))


def collisions(ctx, engine, angles, tolerance=PENETRATION):
    moving = [obj for obj, _ in engine.movers]
    moving_names = {obj.name for obj in moving}
    still = shapes(ctx, [obj for obj in engine.parts.values() if obj.name not in moving_names])
    found = []
    for angle in angles:
        pose_engine(engine.movers, angle)
        live = shapes(ctx, moving)
        names = list(live)
        for index, name in enumerate(names):
            others = [(other, live[other]) for other in names[index + 1:]] + list(still.items())
            for other, shape in others:
                if exempt(engine, name, other):
                    continue
                depth = penetration(live[name], shape)
                if depth > tolerance:
                    found.append({"parts": [name, other], "crank_angle": angle, "depth": round(depth, 6)})
    return found


def nearest_gap(first, second):
    gap = float("inf")
    for point in first.points:
        found = second.tree.find_nearest(point)
        if found[0] is None:
            continue
        location, normal, _, distance = found
        gap = min(gap, distance if (point - location).dot(normal) >= 0.0 else -distance)
    return gap


def valve_clearance(ctx, engine, angles):
    design = engine.design
    smallest = float("inf")
    for angle in angles:
        pose_engine(engine.movers, angle)
        ctx.view_layer.update()
        for cylinder in design.layout_of:
            piston = Shape(engine.parts[f"piston_{cylinder.number}"])
            for key, obj in engine.parts.items():
                if engine.roles[key] == "valve" and key.startswith(f"valve_{cylinder.number}_"):
                    smallest = min(smallest, nearest_gap(Shape(obj), piston))
    return smallest


def crown_heights(engine, angles):
    design = engine.design
    highest = -float("inf")
    for angle in angles:
        pose_engine(engine.movers, angle)
        for cylinder in design.layout_of:
            matrix = engine.parts[f"piston_{cylinder.number}"].matrix_basis
            along = matrix.to_3x3() @ Vector((0.0, 0.0, 1.0))
            highest = max(highest, (matrix.translation.dot(along)) + design.compression_height)
    return highest
