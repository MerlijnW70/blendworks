"""Ground cover masks: obstacles, distance, noise and view masks per population."""

import math

import bpy
import numpy

from .cover_kernels import TriangleTree, box_gaps
from ...core.errors import bad_args
from ...core.ground import mask as water_mask
from .meadow_rules import effect, uses_fields
from ...core.noise_stack import stack_bounds, stack_field
from ..modelling.scatter_masks import ramp, slope_degrees
from ...core.util import get_object

UP = (0.0, 0.0, 1.0)
MAX_CROSSINGS = 64
CROSSING_STEP = 1e-5


def soft_band(values, low, high, edge, floor=-math.inf, ceiling=math.inf):
    inside = ((values >= low) & (values <= high)).astype(float)
    if edge <= 0.0:
        return inside
    rising = numpy.clip((values - low) / edge, 0.0, 1.0) if low > floor else 1.0
    falling = numpy.clip((high - values) / edge, 0.0, 1.0) if high < ceiling else 1.0
    return inside * numpy.minimum(rising, falling)


def world_points(matrix, mesh):
    """The mesh's vertices in world space exactly as matrix @ vertex.co gives them: each product in single precision,
    the row summed in double precision and rounded to single, as mathutils multiplies a matrix and a vector."""
    local = numpy.zeros(3 * len(mesh.vertices), dtype=numpy.float32)
    mesh.vertices.foreach_get("co", local)
    local = local.reshape(-1, 3)
    rows = numpy.array(matrix, dtype=numpy.float32)
    homogeneous = (local[:, 0], local[:, 1], local[:, 2], numpy.ones(len(local), dtype=numpy.float32))
    placed = numpy.zeros((len(local), 3), dtype=numpy.float32)
    for row in range(3):
        total = numpy.zeros(len(local))
        for column, values in enumerate(homogeneous):
            total = total + (rows[row, column] * values).astype(numpy.float64)
        placed[:, row] = total.astype(numpy.float32)
    return placed


def triangle_indices(mesh):
    found = numpy.zeros(3 * len(mesh.loop_triangles), dtype=numpy.int64)
    mesh.loop_triangles.foreach_get("vertices", found)
    return found.reshape(-1, 3)


class Obstacles:
    def __init__(self, objects, depsgraph):
        corners, faces, lows, highs = [], [], [], []
        offset = 0
        for obj in objects:
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            try:
                mesh.calc_loop_triangles()
                placed = world_points(obj.matrix_world, mesh)
                triangles = triangle_indices(mesh) + offset
            finally:
                evaluated.to_mesh_clear()
            corners.append(placed)
            faces.append(triangles)
            offset += len(placed)
            if len(placed):
                points = placed.astype(numpy.float64)
                lows.append(points.min(axis=0))
                highs.append(points.max(axis=0))
        faces = numpy.concatenate(faces) if faces else numpy.zeros((0, 3), dtype=numpy.int64)
        if not len(faces):
            raise bad_args("the distance mask objects have no faces")
        self.coords = numpy.concatenate(corners).astype(numpy.float64)
        self.faces = faces
        self.triangles = TriangleTree(self.coords, faces)
        self.lows, self.highs = numpy.array(lows), numpy.array(highs)

    def box_gaps(self, points):
        return box_gaps(points, self.lows, self.highs)

    @property
    def tree(self):
        """Blender's tree of the obstacles, built on first use for the nearest stone surface point."""
        return self.triangles.blender_tree()

    def inside(self, points):
        """Whether each point lies inside the obstacles: an odd number of surfaces above it."""
        return self.triangles.crossings(points, UP, CROSSING_STEP, MAX_CROSSINGS) % 2 == 1

    def signed_distances(self, points, reach):
        box_gap, enclosed = self.box_gaps(points)
        result = box_gap.copy()
        near = numpy.nonzero(box_gap <= reach)[0]
        if not len(near):
            return result
        gaps = self.triangles.distances(points[near])
        result[near] = gaps
        enclosed_near = near[enclosed[near]]
        if len(enclosed_near):
            within = enclosed_near[self.inside(points[enclosed_near])]
            result[within] = -result[within]
        return result


def obstacle_set(spec, depsgraph, cache):
    key = tuple(sorted(spec["objects"]))
    if key not in cache:
        objects = [get_object(name) for name in key]
        meshes = [obj for obj in objects if obj.type == "MESH"]
        if len(meshes) != len(objects):
            raise bad_args("distance mask objects must be meshes")
        cache[key] = Obstacles(meshes, depsgraph)
    return cache[key]


def distance_mask(points, spec, depsgraph, cache):
    obstacles = obstacle_set(spec, depsgraph, cache)
    low = spec.get("min", -math.inf)
    high = spec.get("max", math.inf)
    edge = spec["edge"]
    reach = (high if math.isfinite(high) else low) + edge
    distances = obstacles.signed_distances(points, max(reach, 0.0))
    return soft_band(distances, low, high, edge)


def noise_mask(points, noise):
    lowest, highest = stack_bounds(noise)
    unit = (stack_field(points, noise) - lowest) / (highest - lowest)
    return numpy.clip((unit - noise["threshold"]) / noise["softness"] + 0.5, 0.0, 1.0)


def view_mask(points, camera, scene, margin):
    matrix = numpy.array(camera.matrix_world.inverted())
    local = points @ matrix[:3, :3].T + matrix[:3, 3]
    depth = -local[:, 2]
    frame = list(camera.data.view_frame(scene=scene))
    half = max(max(abs(corner.x) for corner in frame), max(abs(corner.y) for corner in frame)) * (1.0 + 2.0 * margin)
    if camera.data.type == "ORTHO":
        x, y = numpy.abs(local[:, 0]), numpy.abs(local[:, 1])
    else:
        plane = -frame[0].z
        with numpy.errstate(divide="ignore", invalid="ignore"):
            x = numpy.abs(local[:, 0] / depth * plane)
            y = numpy.abs(local[:, 1] / depth * plane)
    return ((depth > 0.0) & (x <= half) & (y <= half)).astype(float)


def population_masks(surface, population, candidates, context):
    points = candidates.points
    values = numpy.ones(len(points))
    if "slope" in population:
        slope = population["slope"]
        values *= soft_band(slope_degrees(surface.normals[candidates.triangle]), slope[0], slope[1], population["slope_edge"], 0.0, 180.0)
    if "height_range" in population:
        band = population["height_range"]
        values *= soft_band(points[:, 2], band[0], band[1], population["height_edge"])
    if context.get("liquid") is not None and population["liquid"] != "ignore":
        values *= water_mask(context["liquid"], surface, candidates.triangle, candidates.weights, population["liquid"], population["shore"])
    if "attribute" in population:
        spec = population["attribute"]
        attribute = context["attributes"][spec["name"]]
        values *= ramp(surface.interpolate(attribute, candidates.triangle, candidates.weights), spec["range"][0], spec["range"][1])
    if context.get("fields") is not None and uses_fields(population) and len(points):
        values *= numpy.clip(effect(population, context["fields"].at(candidates), "density"), 0.0, 1.0)
        if "drift" in population:
            values *= context["drifts"].mask(population["name"], points)
    return values


def expensive_masks(population, points, context, values):
    alive = numpy.nonzero(values > 0.0)[0]
    for spec in population.get("distance", []):
        if len(alive):
            values[alive] *= distance_mask(points[alive], spec, context["depsgraph"], context["obstacles"])
            alive = alive[values[alive] > 0.0]
    if "noise" in population and len(alive):
        values[alive] *= noise_mask(points[alive], population["noise"])
    return values


def camera_object(name):
    camera = bpy.data.objects.get(name)
    if camera is None or camera.type != "CAMERA":
        raise bad_args(f"{name} is not a camera")
    return camera
