"""The frame of a camera: its axes from a heading and tilt, where points fall in it, its rays, and the tilts that hold a
subject whole inside it with a margin."""

import math

import numpy

from .camera_rules import ABOVE

TILT_STEP = 0.5
MAX_TILT = 30.0
SENSOR = 36.0
UP = numpy.array([0.0, 0.0, 1.0])


class Frame:
    """A camera at eye facing heading (unit, horizontal), tilted up by tilt radians, with a focal length in millimetres on
    a SENSOR mm wide sensor and the frame's width over height aspect. Frame coordinates run -1 to 1 across and up."""

    def __init__(self, eye, heading, tilt, focal, aspect, sensor=SENSOR):
        self.eye = numpy.asarray(eye, dtype=float)
        self.heading = numpy.asarray(heading, dtype=float)
        self.tilt = tilt
        self.focal = focal
        self.aspect = aspect
        self.sensor = sensor
        self.across = 0.5 * sensor / focal
        self.upward = self.across / aspect
        self.forward = numpy.array([heading[0] * math.cos(tilt), heading[1] * math.cos(tilt), math.sin(tilt)])
        self.right = numpy.array([heading[1], -heading[0], 0.0])
        self.up = numpy.cross(self.right, self.forward)

    def project(self, points):
        """Frame coordinates (u, v) of points and their depth along the view; points behind the camera get depth <= 0."""
        offset = numpy.asarray(points, dtype=float) - self.eye
        depth = offset @ self.forward
        safe = numpy.where(depth > 1e-9, depth, 1e-9)
        return numpy.stack([(offset @ self.right) / safe / self.across, (offset @ self.up) / safe / self.upward], axis=1), depth

    def rays(self, columns, rows):
        """Unit rays through the middle of each cell of a columns x rows grid over the frame, with their (u, v)."""
        u = (numpy.arange(columns) + 0.5) / columns * 2.0 - 1.0
        v = 1.0 - (numpy.arange(rows) + 0.5) / rows * 2.0
        grid_u, grid_v = numpy.meshgrid(u, v)
        coords = numpy.stack([grid_u.ravel(), grid_v.ravel()], axis=1)
        rays = self.forward + coords[:, :1] * self.across * self.right + coords[:, 1:] * self.upward * self.up
        return rays / numpy.linalg.norm(rays, axis=1, keepdims=True), coords

    def horizon(self):
        """Where a level line of sight to the far distance crosses the frame, as v."""
        return -math.tan(self.tilt) / self.upward

    def look_at(self, distance=10.0):
        return (self.eye + self.forward * distance).tolist()


def heading_of(yaw):
    return numpy.array([math.cos(yaw), math.sin(yaw)])


def tilts_that_fit(eye, heading, points, focal, aspect, margin, sensor=SENSOR):
    """The tilts in TILT_STEP degree steps within +-MAX_TILT at which every point lies inside the frame with margin (a
    share of the half frame) to spare on every side, as radians."""
    room = 1.0 - margin
    across = 0.5 * sensor / focal
    upward = across / aspect
    tilts = numpy.radians(numpy.arange(-MAX_TILT, MAX_TILT + 1e-9, TILT_STEP))
    heading = numpy.asarray(heading, dtype=float)
    right = numpy.array([heading[1], -heading[0], 0.0])
    offset = numpy.asarray(points, dtype=float) - numpy.asarray(eye, dtype=float)
    level = offset[:, :2] @ heading
    side = offset @ right
    rise = offset[:, 2]
    cosine, sine = numpy.cos(tilts)[:, None], numpy.sin(tilts)[:, None]
    depth = level[None, :] * cosine + rise[None, :] * sine
    height = rise[None, :] * cosine - level[None, :] * sine
    safe = numpy.where(depth > 1e-9, depth, 1e-9)
    inside = (depth > 0.0) & (numpy.abs(side[None, :] / safe / across) <= room) & (numpy.abs(height / safe / upward) <= room)
    return [float(tilt) for tilt in tilts[inside.all(axis=1)]]


def best_tilt(tilts, focal, aspect, horizon_target, sensor=SENSOR):
    """Of the tilts, the one that puts the horizon nearest horizon_target (a v, or None for the level camera)."""
    upward = 0.5 * sensor / focal / aspect
    goal = 0.0 if horizon_target is None else math.atan(-horizon_target * upward)
    return min(tilts, key=lambda tilt: abs(tilt - goal))


def centring_tilt(tilts, eye, heading, middle):
    offset = numpy.asarray(middle, dtype=float) - numpy.asarray(eye, dtype=float)
    pitch = math.atan2(float(offset[2]), float(offset[:2] @ numpy.asarray(heading, dtype=float)))
    return min(tilts, key=lambda tilt: abs(tilt - pitch))


def horizon_above(tilt, focal, aspect, sensor=SENSOR):
    upward = 0.5 * sensor / focal / aspect
    return tilt < -math.atan(upward)


def tilt_choices(tilts, eye, heading, middle, focal, request):
    choices = [(best_tilt(tilts, focal, request.aspect, target, request.sensor), target) for target in request.horizons]
    centred = centring_tilt(tilts, eye, heading, middle)
    if centred not in {tilt for tilt, _ in choices} and horizon_above(centred, focal, request.aspect, request.sensor):
        choices.append((centred, ABOVE))
    return choices


def subject_yaws(eye, centre, focal, placements, sensor=SENSOR):
    """Headings that put the subject's centre at each horizontal placement (a u in the frame) for a level camera."""
    toward = numpy.asarray(centre[:2], dtype=float) - numpy.asarray(eye[:2], dtype=float)
    straight = math.atan2(toward[1], toward[0])
    across = 0.5 * sensor / focal
    return [straight + math.atan(placement * across) for placement in placements]
