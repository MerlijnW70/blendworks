"""Camera placement as a photographer would choose it: stands on walkable ground around a subject are searched, each view
is checked (the subject whole in frame with a margin and in sight, an open near foreground, the must-see features
present) and the views that pass are scored by photographic rules (camera_rules); the best one wins."""

import json
import math

import bpy
import numpy
from mathutils import Vector

from . import camera_frame, camera_rules
from ...core import world as world_state
from .camera_frame import Frame
from .camera_sight import GROUND, KIND_NAMES, OBJECT, SKY, WATER
from ...core.errors import failed

FOREGROUND = 3.0
FOREGROUND_GAP = 0.8
FOREGROUND_PLANTS = 0.2
NEAR_LINE = 0.0
NEAR_TALL = 0.5
CROSSING_TALL = 1.0
MIRROR_SHORE = 2.0
SHORE_STEP = 0.25
SHORE_REACH = 60.0
CROSSING_PLANTS = 0.2
EARTH_RADIUS = 6_371_000.0
BAND_DIPS = (0.05, 0.2, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0)
BAND_COLUMNS = 64
SUBJECT_VISIBLE = 0.5
MUST_SEE_SHARE = 0.1
MARGIN = 0.1
MAX_SLOPE = 30.0
PLACEMENTS = (-camera_rules.THIRD, 0.0, camera_rules.THIRD)
HORIZONS = {"lower_third": (-camera_rules.THIRD,), "upper_third": (camera_rules.THIRD,), "middle": (0.0,), "above": (camera_rules.ABOVE,),
            "third": (-camera_rules.THIRD, camera_rules.THIRD), "free": (None,)}
FOCAL_MARKS = (14.0, 16.0, 18.0, 20.0, 24.0, 28.0, 35.0, 50.0, 70.0, 85.0, 105.0, 135.0, 200.0, 300.0, 400.0, 600.0)
COARSE_RAYS = (14, 8)
FINE_RAYS = (24, 14)
STAND_GRID = 28
KEPT = 10
SUBJECT_SAMPLES = 48


class Request:
    """The parsed arguments of one composition."""

    def __init__(self, args, aspect):
        self.eye_range = tuple(args["eye_height"])
        self.lenses = [mark for mark in FOCAL_MARKS if args["lens"][0] <= mark <= args["lens"][1]] or [float(args["lens"][0])]
        self.lenses.sort(reverse=True)
        self.relation = args["sun"]
        self.horizons = HORIZONS[args["horizon"]]
        self.must_see = list(args.get("must_see", []))
        self.anchors = set(args.get("anchors", []))
        self.aspect = aspect
        self.distance = args.get("distance")


def subject_points(names, point, radius, depsgraph, boxes=None):
    """Points that must show (the corners of each part's bounding box), points to test sight against (vertices and face
    centres spread over the parts) and the subject's middle."""
    if names:
        corners, samples = [], []
        for name in names:
            obj = bpy.data.objects[name]
            if boxes and name in boxes:
                parts = boxes[name].reshape(-1, 3)
                low, high = parts.min(axis=0), parts.max(axis=0)
                corners.extend([[(low, high)[i][0], (low, high)[j][1], (low, high)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
                centres = boxes[name].mean(axis=1)
                samples.extend(centres[:: max(1, len(centres) // SUBJECT_SAMPLES)].tolist())
                continue
            corners.extend(list(obj.matrix_world @ Vector(corner)) for corner in obj.bound_box)
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh() if obj.type in ("MESH", "CURVE", "FONT") else None
            if mesh is not None and len(mesh.vertices):
                local = numpy.zeros(len(mesh.vertices) * 3)
                mesh.vertices.foreach_get("co", local)
                centres = numpy.zeros(len(mesh.polygons) * 3)
                mesh.polygons.foreach_get("center", centres)
                matrix = numpy.array(obj.matrix_world)
                points = numpy.vstack([local.reshape(-1, 3), centres.reshape(-1, 3)]) @ matrix[:3, :3].T + matrix[:3, 3]
                samples.extend(points[:: max(1, len(points) // SUBJECT_SAMPLES)].tolist())
            if mesh is not None:
                evaluated.to_mesh_clear()
        corners = numpy.array(corners)
        samples = numpy.array(samples) if samples else corners
    else:
        centre = numpy.asarray(point, dtype=float)
        offsets = numpy.array([[i, j, k] for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)], dtype=float) * radius / math.sqrt(3.0)
        corners = centre + offsets
        samples = numpy.vstack([centre[None, :], centre + offsets * 0.5])
    middle = 0.5 * (corners.min(axis=0) + corners.max(axis=0))
    return corners, samples, middle


def scene_footprints(scene):
    """The ground plan of every mesh rays can meet, as (n, 2, 2) boxes [low xy, high xy], and the low and high corners
    of them all."""
    boxes = []
    for obj in scene.objects:
        if obj.type == "MESH" and not obj.hide_viewport:
            corners = numpy.array([list(obj.matrix_world @ Vector(corner)) for corner in obj.bound_box])
            boxes.append(corners)
    if not boxes:
        return numpy.zeros((0, 2, 2)), numpy.zeros(3), numpy.zeros(3)
    corners = numpy.concatenate(boxes)
    return numpy.array([[box[:, :2].min(axis=0), box[:, :2].max(axis=0)] for box in boxes]), corners.min(axis=0), corners.max(axis=0)


def toward_sun(scene):
    suns = [obj for obj in scene.objects if obj.type == "LIGHT" and obj.data.type == "SUN" and not obj.hide_render]
    if not suns:
        return None
    return numpy.array(suns[0].matrix_world.to_3x3().col[2])


def water_lines(scene):
    """The outlines of the water surfaces: their boundary edges, as two-point lines."""
    corners, faces = world_state.liquids().surfaces(world_state.liquid_bodies(scene))
    if not len(faces):
        return numpy.zeros((0, 2, 3))
    edges = numpy.sort(numpy.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    unique, counts = numpy.unique(edges, axis=0, return_counts=True)
    outline = unique[counts == 1]
    outline = outline[:: max(1, len(outline) // 1500)]
    return corners[outline]


def path_lines(ground):
    """The worn paths meadow_fields left on the ground, as two-point pieces."""
    pieces = []
    for name in ground:
        for line in json.loads(bpy.data.objects[name].data.get("meadow_paths", "[]")):
            points = numpy.asarray(line, dtype=float)
            if len(points) >= 2:
                pieces.append(numpy.stack([points[:-1], points[1:]], axis=1))
    return numpy.concatenate(pieces) if pieces else numpy.zeros((0, 2, 3))


class Composer:
    def __init__(self, scene, sight, request, subject, lines, sun, point=(None, 0.0)):
        self.scene = scene
        self.sight = sight
        self.request = request
        self.corners, self.samples, self.middle = subject
        self.lines = lines
        self.sun = sun
        self.point = point
        self.has_water = bool(sight.liquids)
        self.refused = {"steep": 0, "under_water": 0, "covered": 0, "framing": 0, "subject_hidden": 0, "world_edge": 0,
                        "foreground": 0, "stems": 0, "must_see": 0}
        self.weights = camera_rules.weights(request.must_see, request.relation)
        self.footprints, low, high = scene_footprints(scene)
        self.world = 2.0 * float(numpy.linalg.norm(high - low))
        self.floor = float(low[2])
        self.searched = 0
        extent = self.corners.max(axis=0) - self.corners.min(axis=0)
        self.radius = 0.5 * float(math.hypot(extent[0], extent[1]))
        self.top = float(self.corners[:, 2].max())

    def ring(self):
        if self.request.distance is not None:
            return tuple(self.request.distance)
        extent = self.corners.max(axis=0) - self.corners.min(axis=0)
        span = max(float(math.hypot(extent[0], extent[1])), float(extent[2]) * self.request.aspect, 1.0)
        longest = 0.5 * camera_frame.SENSOR / max(self.request.lenses)
        return self.radius + 1.0, self.radius + 1.5 * span / (2.0 * longest * (1.0 - MARGIN))

    def stand(self, x, y, eye_height):
        ground = self.sight.ground_at(x, y, self.top + 1000.0)
        if ground is None:
            return None
        z, normal = ground
        point = (x, y, z)
        reason = self.sight.footing(point, normal, eye_height, MAX_SLOPE)
        if reason is not None:
            self.refused[reason] += 1
            return None
        return numpy.array([x, y, z + eye_height])

    def views(self, eye):
        """Every framing of the subject from eye: per placement of the subject across the frame, the longest lens that
        holds it whole, at each horizon height asked for."""
        for placement in PLACEMENTS:
            for focal in self.request.lenses:
                yaw = camera_frame.subject_yaws(eye, self.middle, focal, (placement,))[0]
                heading = camera_frame.heading_of(yaw)
                tilts = camera_frame.tilts_that_fit(eye, heading, self.corners, focal, self.request.aspect, MARGIN)
                if tilts:
                    for target in self.request.horizons:
                        yield Frame(eye, heading, camera_frame.best_tilt(tilts, focal, self.request.aspect, target), focal, self.request.aspect), target
                    break

    def judge(self, eye, rays_size):
        """The best scored view from eye, or None when no view passes the checks."""
        self.searched += 1
        visible = self.sight.visible(eye, self.samples, *self.point)
        if visible.mean() < SUBJECT_VISIBLE:
            self.refused["subject_hidden"] += 1
            return None
        best, framed = None, False
        for frame, target in self.views(eye):
            framed = True
            view = self.score(frame, target, rays_size, float(visible.mean()))
            if view is not None and (best is None or view["total"] > best["total"]):
                best = view
        if not framed:
            self.refused["framing"] += 1
        return best

    def score(self, frame, target, rays_size, visible):
        rays, coords = frame.rays(*rays_size)
        reach = max(4.0 * (float(numpy.linalg.norm(self.middle - frame.eye)) + self.radius) + 100.0, self.world)
        kinds, names, distances, seen = self.sight.cast(frame.eye, rays, reach)
        if self.off_world(frame, kinds, rays) or self.off_world(frame, *self.horizon_band(frame, reach)):
            self.refused["world_edge"] += 1
            return None
        lower = coords[:, 1] < 0.0
        blocked = (kinds == OBJECT) & (distances < FOREGROUND)
        near_open = self.sight.transmission(frame.eye, rays[lower], distances[lower], FOREGROUND) * ~blocked[lower]
        eye_height = float(frame.eye[2] - self.sight.ground_at(frame.eye[0], frame.eye[1], frame.eye[2] + 1.0)[0])
        plants = self.sight.tall_plants(frame, FOREGROUND, NEAR_LINE, shortest=NEAR_TALL * eye_height)
        if float(near_open.mean()) < FOREGROUND_GAP or plants > FOREGROUND_PLANTS:
            self.refused["foreground"] += 1
            return None
        uv, depth = frame.project(self.corners)
        bottom, top = max(float(self.corners[:, 2].min()), float(self.samples[:, 2].min())), float(self.corners[:, 2].max())
        left, right = max(-1.0, float(uv[:, 0].min())), min(1.0, float(uv[:, 0].max()))
        span = (left + (right - left) * camera_rules.THIRD, right - (right - left) * camera_rules.THIRD)
        crossing = self.sight.tall_plants(frame, float(depth.min()), 0.0, 0.5 * (bottom + top), span,
                                          CROSSING_TALL * eye_height)
        if crossing > CROSSING_PLANTS:
            self.refused["stems"] += 1
            return None
        shares = self.must_see_shares(frame, kinds, names, seen)
        if any(share < MUST_SEE_SHARE for share in shares.values()):
            self.refused["must_see"] += 1
            return None
        centre = 0.5 * (uv.min(axis=0) + uv.max(axis=0))
        anchors = kinds.copy()
        if self.request.anchors:
            anchors = numpy.where([name in self.request.anchors for name in names], kinds, GROUND)
        scores = {
            "thirds": camera_rules.thirds(centre),
            "light": camera_rules.light(frame.heading, self.sun, self.request.relation),
            "mirror": self.mirror(frame, kinds, coords, distances, rays, seen, uv) if self.has_water else None,
            "horizon": camera_rules.horizon(frame.horizon(), target) if target is not None else None,
            "anchor": camera_rules.anchor(anchors, coords, distances, seen),
            "leading": camera_rules.leading(frame, self.lines, centre),
        }
        shown = {KIND_NAMES[kind]: round(float((kinds == kind).mean()), 4) for kind in range(len(KIND_NAMES))}
        return {"frame": frame, "total": camera_rules.total(scores, self.weights), "scores": scores, "must_see": shares,
                "shown": shown, "foreground_open": float(near_open.mean()), "foreground_plants": plants, "crossing_plants": crossing,
                "subject_visible": visible}

    def off_world(self, frame, kinds, rays):
        """Whether a ray below the horizon meets nothing although it comes down to the level of the lowest ground nearer
        than the Earth's horizon, sqrt(2 R h) for an eye h over that ground, at a place no part of the scene stands
        over: the frame would show the end of the world, an empty void under the sky."""
        falling = (kinds == SKY) & (rays[:, 2] < 0.0)
        if not falling.any():
            return False
        drop = max(float(frame.eye[2]) - self.floor, 1e-3)
        length = drop / -rays[falling, 2]
        landing = frame.eye[:2] + rays[falling, :2] * length[:, None]
        near = numpy.hypot(*(landing - frame.eye[:2]).T) < math.sqrt(2.0 * EARTH_RADIUS * drop)
        covered = ((landing[:, None, :] >= self.footprints[None, :, 0]) & (landing[:, None, :] <= self.footprints[None, :, 1])).all(axis=2).any(axis=1)
        return bool((near & ~covered).any())

    def horizon_band(self, frame, reach):
        """Rays across the whole width of the frame just under the horizon, at BAND_DIPS degrees below the Earth's
        horizon dip, where a view runs farthest and an end of the world shows first; with their kinds."""
        drop = max(float(frame.eye[2]) - self.floor, 1e-3)
        horizon = math.sqrt(2.0 * drop / EARTH_RADIUS)
        rows = [math.tan(-horizon - math.radians(dip) - frame.tilt) / frame.upward for dip in BAND_DIPS]
        rows = [row for row in rows if -1.0 <= row <= 1.0]
        if not rows:
            return numpy.zeros(0, dtype=int), numpy.zeros((0, 3))
        u = numpy.linspace(-1.0, 1.0, BAND_COLUMNS)
        coords = numpy.array([[column, row] for row in rows for column in u])
        rays = frame.forward + coords[:, :1] * frame.across * frame.right + coords[:, 1:] * frame.upward * frame.up
        rays /= numpy.linalg.norm(rays, axis=1, keepdims=True)
        kinds, _, _, _ = self.sight.cast(frame.eye, rays, reach, cover=False)
        return kinds, rays

    def mirror(self, frame, kinds, coords, distances, rays, seen, uv):
        """The mirror score: the subject mirrored in the water surface it is seen over, where that falls in the frame."""
        water = kinds == WATER
        if not water.any():
            return 0.0
        level = float(numpy.median(frame.eye[2] + rays[water, 2] * distances[water]))
        mirrored = self.corners * numpy.array([1.0, 1.0, -1.0]) + numpy.array([0.0, 0.0, 2.0 * level])
        image, depth = frame.project(mirrored)
        image = image[depth > 0.0]
        if not len(image):
            return 0.0
        rows = (max(-1.0, float(image[:, 1].min())), min(1.0, float(image[:, 1].max())))
        span = (float(uv[:, 0].min()), float(uv[:, 0].max()))
        score = camera_rules.mirror(kinds, coords, seen, span, rows)
        if self.weights["mirror"] > camera_rules.WEIGHTS["mirror"]:
            score *= min(1.0, MIRROR_SHORE / max(self.shore_distance(frame, level), 1e-6))
        return score

    def shore_distance(self, frame, level):
        """How far the view runs over land before it reaches the water, straight ahead along the ground."""
        top = float(frame.eye[2]) + 10.0
        for distance in numpy.arange(SHORE_STEP, SHORE_REACH, SHORE_STEP):
            spot = frame.eye[:2] + frame.heading * distance
            ground = self.sight.ground_at(float(spot[0]), float(spot[1]), top)
            if ground is None or ground[0] < level:
                return float(distance)
        return SHORE_REACH

    def must_see_shares(self, frame, kinds, names, seen):
        shares = {}
        for feature in self.request.must_see:
            if feature == "water":
                shares[feature] = float(((kinds == WATER) * seen).mean())
            elif feature == "horizon":
                shares[feature] = float((kinds == SKY).mean()) if abs(frame.horizon()) < 1.0 else 0.0
            else:
                shares[feature] = float(numpy.mean([name == feature for name in names]))
        return shares

    def search(self):
        low, high = self.ring()
        step = max(0.5, high / STAND_GRID)
        middle_eye = 0.5 * (self.request.eye_range[0] + self.request.eye_range[1])
        coarse = []
        for x in numpy.arange(self.middle[0] - high, self.middle[0] + high + 1e-9, step):
            for y in numpy.arange(self.middle[1] - high, self.middle[1] + high + 1e-9, step):
                if not low <= math.hypot(x - self.middle[0], y - self.middle[1]) <= high:
                    continue
                eye = self.stand(float(x), float(y), middle_eye)
                if eye is not None:
                    view = self.judge(eye, COARSE_RAYS)
                    if view is not None:
                        coarse.append((view["total"], float(x), float(y)))
        coarse.sort(reverse=True)
        best = None
        heights = sorted({self.request.eye_range[0], middle_eye, self.request.eye_range[1]})
        for _, x, y in coarse[:KEPT]:
            for dx in (-step / 3.0, 0.0, step / 3.0):
                for dy in (-step / 3.0, 0.0, step / 3.0):
                    for height in heights:
                        eye = self.stand(x + dx, y + dy, height)
                        if eye is None:
                            continue
                        view = self.judge(eye, FINE_RAYS)
                        if view is not None and (best is None or view["total"] > best["total"]):
                            best = dict(view, eye_height=height)
        if best is None:
            raise failed(f"no stand within {low:.1f} to {high:.1f} m of the subject passes the checks: {self.refused}")
        return best
