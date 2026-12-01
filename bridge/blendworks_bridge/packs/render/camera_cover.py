"""How much the ground cover a ground_cover call would grow dims the camera's view, before it is grown.

Each population that stands up from the ground dims a level view through it by an extinction coefficient per metre
(Monsi & Saeki 1953, light in plant stands): k = G * LAD, the leaf area density LAD times G, the mean projection of a unit
of leaf area on the view. Upright blades seen from the side project 2/pi of their area (Ross 1981, the G function of
vertical leaves). The leaf area density at the ground is the population's density (per square metre) times the width of
its blades or of its stem and leaves; it thins out with height as the plants end (their heights spread evenly over the
population's height range) and as tapered blades narrow to their tips. The density follows what ground_cover itself
applies: the density responses to the meadow fields, the population's noise patches and its liquid mode. Slope limits are
left out, so the dimming is never less than ground_cover would grow. The dimming is the mean over the clumps a population
grows in; near the lens, where one clump can fill the picture, tall_plants counts instead the plants expected to rise
into it."""

import math

import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from . import scene_probes
from ...core import world as world_state
from ...core.errors import bad_args
from ...core.ground import band as water_band

VERTICAL_G = 2.0 / math.pi
LIQUID_REACH = 3.0
MAX_CELLS = 640
NEAR_STEP = 0.25
FAR_SHARE = 0.05


def layers(target, spec, depsgraph, scene):
    """Per population of spec (ground_cover arguments) that stands up: (low, high) height it stands to (its blades'
    length times the cosine of their lean), tapered, the extinction
    coefficient per metre at the ground and the plants per square metre at each vertex of target, and how far its
    tallest plants lean out sideways."""
    points, standing = scene_probes.occluders(target, spec, depsgraph, scene)
    depth = water_depth(target, depsgraph)
    found = []
    for entry in standing:
        density = entry["density"]
        if depth is not None:
            density *= water_band(-depth, entry["liquid"], entry["shore"])
        found.append((entry["heights"], entry["tapered"], density * entry["width"] * VERTICAL_G, density, entry["lean"]))
    return points, found


def water_depth(target, depsgraph):
    try:
        liquids = world_state.liquids()
    except world_state.WorldError:
        return None
    return liquids.depth_at(target, depsgraph, LIQUID_REACH)


def profile(above, heights, tapered):
    """The share of the extinction at the ground left at `above` metres over it: the plants still that tall and, for
    blades that taper to a tip, the width left at that height (a share 1 - above / height of a blade's base)."""
    low, high = heights
    above = numpy.asarray(above, dtype=float)
    floor = numpy.maximum(above, low)
    spread = max(high - low, 1e-6)
    if tapered:
        left = ((high - floor) - above * numpy.log(high / numpy.maximum(floor, 1e-6))) / spread
        left = numpy.where(above <= 0.0, 1.0, left)
    else:
        left = (high - floor) / spread
    return numpy.where(above < high, numpy.clip(left, 0.0, 1.0), 0.0)


class CoverGrid:
    """The cover's extinction and the ground under it on a square grid over the cover target, to march rays through."""

    def __init__(self, target_name, spec, depsgraph, scene):
        target = bpy.data.objects.get(target_name)
        if target is None or target.type != "MESH":
            raise bad_args(f"cover target {target_name} is not a mesh object")
        points, found = layers(target, spec, depsgraph, scene)
        self.empty = not found or not len(points)
        if self.empty:
            return
        low, high = points[:, :2].min(axis=0), points[:, :2].max(axis=0)
        spacing = float(numpy.median(numpy.linalg.norm(numpy.diff(points[: min(len(points), 2000), :2], axis=0), axis=1)))
        self.cell = max(spacing, float((high - low).max()) / MAX_CELLS, 0.05)
        self.origin = low
        self.shape = tuple(int(n) for n in numpy.ceil((high - low) / self.cell) + 1)
        tree = KDTree(len(points))
        for index, (x, y) in enumerate(points[:, :2].tolist()):
            tree.insert((x, y, 0.0), index)
        tree.balance()
        xs = low[0] + numpy.arange(self.shape[0]) * self.cell
        ys = low[1] + numpy.arange(self.shape[1]) * self.cell
        nearest = numpy.array([tree.find((float(x), float(y), 0.0))[1] for x in xs for y in ys])
        self.ground = ground_heights(target, depsgraph, xs, ys, points[nearest, 2]).reshape(self.shape)
        self.layers = [(heights, tapered, extinction[nearest].reshape(self.shape)) for heights, tapered, extinction, _, _ in found]
        self.densities = [(heights, density[nearest].reshape(self.shape), lean) for heights, _, _, density, lean in found]
        self.tallest = max(heights[1] for heights, _, _, _, _ in found)
        self.floor = float(self.ground.min())
        self.ceiling = float(self.ground.max()) + self.tallest

    def depth(self, eye, rays, reach, limit=None):
        """Optical depth of the cover along each ray from eye up to its own reach (and up to limit metres, when given)."""
        if self.empty or not len(rays):
            return numpy.zeros(len(rays))
        end = numpy.minimum(reach, limit) if limit is not None else numpy.asarray(reach, dtype=float)
        corners = self.origin + numpy.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]) * (numpy.array(self.shape) - 1) * self.cell
        end = numpy.minimum(end, float(numpy.hypot(*(corners - eye[:2]).T).max()) / numpy.maximum(numpy.hypot(rays[:, 0], rays[:, 1]), 1e-3))
        steps, first, counts = self.marched(eye, rays, end)
        ray = numpy.repeat(numpy.arange(len(rays)), counts)
        offsets = numpy.cumsum(counts) - counts
        step = first[ray] + numpy.arange(len(ray)) - offsets[ray]
        spots = eye + rays[ray] * steps[step, None]
        index = numpy.rint((spots[:, :2] - self.origin) / self.cell).astype(int)
        inside = (index[:, 0] >= 0) & (index[:, 1] >= 0) & (index[:, 0] < self.shape[0]) & (index[:, 1] < self.shape[1])
        ray, spots, index = ray[inside], spots[inside], index[inside]
        above = spots[:, 2] - self.ground[index[:, 0], index[:, 1]]
        low = (above > 0.0) & (above < self.tallest)
        ray, above, index = ray[low], above[low], index[low]
        total = numpy.zeros(len(above))
        for heights, tapered, extinction in self.layers:
            total += extinction[index[:, 0], index[:, 1]] * profile(above, heights, tapered)
        return numpy.bincount(ray, weights=total, minlength=len(rays)) * self.cell


    def marched(self, eye, rays, end):
        steps = numpy.arange(0.5 * self.cell, float(numpy.max(end)) + self.cell, self.cell)
        reached = numpy.searchsorted(steps, end, side="left")
        rise = rays[:, 2]
        low, high = self.floor - eye[2], self.ceiling - eye[2]
        with numpy.errstate(divide="ignore", invalid="ignore"):
            enter = numpy.where(rise > 0.0, low / rise, numpy.where(rise < 0.0, high / rise, 0.0))
            leave = numpy.where(rise > 0.0, high / rise, numpy.where(rise < 0.0, low / rise, numpy.inf))
        level = rise == 0.0
        outside = level & ((low >= 0.0) | (high <= 0.0))
        enter = numpy.where(level, 0.0, numpy.maximum(enter, 0.0))
        first = numpy.searchsorted(steps, enter, side="left")
        last = numpy.minimum(reached, numpy.searchsorted(steps, leave, side="right"))
        first = numpy.maximum(first - 1, 0)
        last = numpy.minimum(last + 1, reached)
        counts = numpy.where(outside, 0, numpy.maximum(last - first, 0))
        return steps, first, counts

    def sample(self, values, xy):
        """values (one per grid cell) at the points xy, interpolated between the four cells around each."""
        return self.interpolate(values, self.corners(xy))

    def corners(self, xy):
        place = (numpy.asarray(xy, dtype=float) - self.origin) / self.cell
        low = numpy.clip(numpy.floor(place).astype(int), 0, numpy.array(self.shape) - 2)
        part = numpy.clip(place - low, 0.0, 1.0)
        i, j, u, v = low[:, 0], low[:, 1], part[:, 0], part[:, 1]
        return i, j, u, v

    def interpolate(self, values, corners):
        i, j, u, v = corners
        return (values[i, j] * (1 - u) * (1 - v) + values[i + 1, j] * u * (1 - v) + values[i, j + 1] * (1 - u) * v
                + values[i + 1, j + 1] * u * v)

    def tall_plants(self, frame, reach, line, target=None, span=None, shortest=0.0):
        """How many plants the cover is expected to stand within reach metres of the lens, in front of it and inside the
        frame's width widened by how far each population's tallest plant leans out (height times the sine of its lean),
        that rise above the sight line through the frame at height line (a v): plants that stand up into that part of
        the picture rather than lining its bottom edge. With target (a height reached at distance reach) the sight line
        runs from the eye to that height instead, and span (u from, u to) narrows the width to those columns: the plants
        that stand between the lens and the subject and cross it. The ground is sampled every NEAR_STEP metres near the
        lens and every FAR_SHARE of the distance farther out. Only plants at least shortest metres tall count: stems
        that stand out on their own, not the low cover the dimming already counts."""
        if self.empty or min(self.shape) < 2:
            return 0.0
        widest = max(lean for _, _, lean in self.densities)
        right = numpy.array([frame.heading[1], -frame.heading[0]])
        rings, step = [], []
        level = 0.5 * NEAR_STEP
        while level < reach:
            rings.append(level)
            step.append(max(NEAR_STEP, level * FAR_SHARE))
            level += step[-1]
        if not rings:
            return 0.0
        rings, step = numpy.array(rings), numpy.array(step)
        first, last = (-1.0, 1.0) if span is None else span
        start, end = rings * frame.across * first - widest, rings * frame.across * last + widest
        width = 0.5 * (end - start)
        count = numpy.maximum(1, numpy.ceil(2.0 * width / step).astype(int))
        ring = numpy.repeat(numpy.arange(len(rings)), count)
        within = numpy.arange(len(ring)) - (numpy.cumsum(count) - count)[ring]
        sides = start[ring] + (within + 0.5) / count[ring] * 2.0 * width[ring]
        levels = rings[ring]
        points = frame.eye[:2] + levels[:, None] * frame.heading + sides[:, None] * right
        areas = (2.0 * width * step / count)[ring]
        place = (points - self.origin) / self.cell
        areas = areas * ((place >= 0.0) & (place <= numpy.array(self.shape) - 1.0)).all(axis=1)
        if target is None:
            sight = frame.eye[2] + levels * math.tan(frame.tilt + math.atan(line * frame.upward))
        else:
            sight = frame.eye[2] + (target - frame.eye[2]) * levels / max(reach, 1e-6)
        first, last = (-1.0, 1.0) if span is None else span
        around = self.corners(points)
        above = sight - self.interpolate(self.ground, around)
        total = 0.0
        for (low, high), density, lean in self.densities:
            taller = numpy.clip((high - numpy.maximum(numpy.maximum(above, low), shortest)) / max(high - low, 1e-6), 0.0, 1.0)
            inside = (sides >= levels * frame.across * first - lean) & (sides <= levels * frame.across * last + lean)
            total += float((self.interpolate(density, around) * taller * areas * inside).sum())
        return total


def ground_heights(target, depsgraph, xs, ys, fallback):
    """The target's height straight under each grid cell, by a ray down its evaluated surface; the nearest vertex's
    height where the ray misses."""
    evaluated = target.evaluated_get(depsgraph)
    tree = BVHTree.FromObject(evaluated, depsgraph)
    matrix = target.matrix_world
    inverse = matrix.inverted()
    top = max(v.co.z for v in evaluated.data.vertices) + 10.0 if evaluated.data.vertices else 10.0
    down = (inverse.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    found = numpy.array(fallback, dtype=float)
    index = 0
    for x in xs:
        for y in ys:
            origin = inverse @ Vector((float(x), float(y), 0.0))
            origin.z = top
            hit = tree.ray_cast(origin, down)
            if hit[0] is not None:
                found[index] = (matrix @ hit[0]).z
            index += 1
    return found
