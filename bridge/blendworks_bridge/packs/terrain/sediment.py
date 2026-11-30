"""Sediment on banks and beds, sorted by the flow.

A bed keeps the grains the flow cannot move and loses the finer ones, so the grain size on a bed is the largest one the
flow can just move there: the Shields criterion. The bed shear stress is tau = rho Cf v^2 (Cf 0.004, the drag
coefficient of gravel and sand beds, Chow 1959), a grain of diameter d moves when tau > theta_c (rho_s - rho) g d with
theta_c = 0.047 (Meyer-Peter and Mueller 1948), so d = rho Cf v^2 / (theta_c (rho_s - rho) g): about 5 mm (fine gravel)
at 1 m/s, 0.5 mm (sand) at 0.3 m/s and silt in slack water, as the Hjulstrom curve has it. The local velocity follows
Manning's law across the section, v = V (h / H)^(2/3): slower in the shallows and over the inner bend's point bar, where
the depth h is less than the thalweg's H. Lakes have no current: their beds are fine. On the bank the flood leaves finer
grains the higher it reaches (overbank fines, Pizzuto 1987): the grain halves every OVERBANK_HALVING metres above the
water line.

Grain sizes are carried as the Wentworth phi scale (Krumbein 1934), phi = -log2(d / 1 mm): mud below 0.0625 mm (phi above
4), sand to 2 mm, gravel to 64 mm, cobbles above. The meadow field `grain` holds (8 - phi) / 16 between 0 (0.004 mm,
clay) and 1 (256 mm, boulders)."""
import math

import numpy

from ..liquids import liquid_world

WATER_DENSITY = 1000.0
GRAIN_DENSITY = 2650.0
GRAVITY = 9.81
DRAG = 0.004
SHIELDS = 0.047
SPEED_ATTRIBUTE = "lq_speed"
DEPTH_ATTRIBUTE = "lq_depth"
FLOW_ATTRIBUTE = "lq_flow"
OVERBANK_HALVING = 0.15
FINEST = 0.004
COARSEST = 256.0
CLASSES = {"mud": (FINEST, 0.0625), "sand": (0.0625, 2.0), "gravel": (2.0, 64.0), "cobble": (64.0, COARSEST)}


def mobile_grain(speed):
    """Diameter in millimetres of the largest grain a flow of this mean speed (m/s) moves: the grain its bed keeps."""
    speed = numpy.asarray(speed, dtype=float)
    stress = WATER_DENSITY * DRAG * speed * speed
    metres = stress / (SHIELDS * (GRAIN_DENSITY - WATER_DENSITY) * GRAVITY)
    return numpy.clip(metres * 1000.0, FINEST, COARSEST)


def grain_field(millimetres):
    phi = -numpy.log2(numpy.asarray(millimetres, dtype=float))
    return numpy.clip((8.0 - phi) / 16.0, 0.0, 1.0)


def grain_of_field(values):
    return 2.0 ** (numpy.asarray(values, dtype=float) * 16.0 - 8.0)


def class_of(millimetres):
    for name, (low, high) in CLASSES.items():
        if millimetres < high:
            return name
    return "cobble"


class Flow:
    """The speed and depth of the scene's liquids at their surface points, from the attributes liquid_body writes."""

    def __init__(self, scene):
        from mathutils.kdtree import KDTree

        points, speeds, depths, deepest, flows = [], [], [], [], []
        for obj in liquid_world.liquid_objects(scene):
            mesh = obj.data
            count = len(mesh.vertices)
            if not count:
                continue
            local = numpy.empty(count * 3)
            mesh.vertices.foreach_get("co", local)
            matrix = numpy.array(obj.matrix_world)
            world = local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
            speed = read(mesh, SPEED_ATTRIBUTE, count)
            depth = read(mesh, DEPTH_ATTRIBUTE, count)
            points.append(world)
            flows.append(read_vectors(mesh, FLOW_ATTRIBUTE, count) @ matrix[:3, :3].T)
            speeds.append(speed)
            depths.append(depth)
            deepest.append(numpy.full(count, max(float(depth.max()), 1e-3)))
        self.empty = not points
        if self.empty:
            return
        self.points = numpy.concatenate(points)
        self.speed = numpy.concatenate(speeds)
        self.depth = numpy.concatenate(depths)
        self.deepest = numpy.concatenate(deepest)
        self.flow = numpy.concatenate(flows)
        self.tree = KDTree(len(self.points))
        for index, point in enumerate(self.points.tolist()):
            self.tree.insert(point, index)
        self.tree.balance()

    def direction(self, points):
        """Unit flow direction (x, y, 0) of the nearest water at each point; zero where the water stands still."""
        result = numpy.zeros((len(points), 3))
        if self.empty:
            return result
        for row, point in enumerate(numpy.asarray(points, dtype=float).tolist()):
            _, index, _ = self.tree.find(point)
            flat = numpy.array([self.flow[index][0], self.flow[index][1], 0.0])
            length = float(numpy.linalg.norm(flat))
            if length > 1e-9:
                result[row] = flat / length
        return result

    def local_speed(self, points, elevation):
        """Speed of the flow at ground points, in m/s: Manning across the section, V (h / H)^(2/3) of the nearest water's
        speed with h the depth here (under water) or at the water's edge (on the bank)."""
        result = numpy.zeros(len(points))
        if self.empty:
            return result
        for row, point in enumerate(numpy.asarray(points, dtype=float).tolist()):
            _, index, _ = self.tree.find(point)
            wet = elevation[row] < 0.0
            depth = -float(elevation[row]) if wet else float(self.depth[index])
            reference = self.deepest[index]
            result[row] = self.speed[index] * (min(max(depth, 0.0), reference) / reference) ** (2.0 / 3.0)
        return result

    def grain(self, points, elevation):
        """Grain diameter in millimetres at ground points with their elevation above the water surface (negative under
        water): the bed keeps what the local flow cannot move; the bank keeps what the flood leaves, finer with height."""
        if self.empty:
            return numpy.full(len(points), FINEST)
        result = mobile_grain(self.local_speed(points, elevation))
        above = numpy.maximum(numpy.asarray(elevation, dtype=float), 0.0)
        return numpy.clip(result * 0.5 ** (above / OVERBANK_HALVING), FINEST, COARSEST)


def read_vectors(mesh, name, count):
    attribute = mesh.attributes.get(name)
    values = numpy.zeros(count * 3, dtype=numpy.float32)
    if attribute is not None and attribute.domain == "POINT" and attribute.data_type == "FLOAT_VECTOR" and len(attribute.data) == count:
        attribute.data.foreach_get("vector", values)
    return values.reshape(-1, 3).astype(float)


def read(mesh, name, count):
    attribute = mesh.attributes.get(name)
    values = numpy.zeros(count, dtype=numpy.float32)
    if attribute is not None and attribute.domain == "POINT" and len(attribute.data) == count:
        attribute.data.foreach_get("value", values)
    return values.astype(float)
