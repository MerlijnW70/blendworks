import math

import numpy
from mathutils import Vector

SWEEP_STEPS = 24
SENSOR = 36.0
RIG_SOURCE = ("product lighting of studio practice: a large soft key high at the front side, a larger fill on the camera's other side at a key-to-fill "
              "lighting ratio of 2:1 to 4:1, and a rim light behind for separation (Hunter, Biver and Fuqua, Light: Science and Magic, 5th ed. 2015, ch. 3-5)")
LIGHTS = {
    "key": {"azimuth": 50.0, "elevation": 52.0, "distance": 2.2, "size": 0.7, "share": 1.0},
    "fill": {"azimuth": -55.0, "elevation": 12.0, "distance": 2.6, "size": 1.6, "share": None},
    "rim": {"azimuth": 130.0, "elevation": 58.0, "distance": 2.0, "size": 0.5, "share": None},
}
ROOM_LIGHTS = {
    "key": {"azimuth": 60.0, "elevation": 40.0, "distance": 2.6, "size": 0.6, "share": 1.0},
    "fill": {"azimuth": -60.0, "elevation": 15.0, "distance": 3.0, "size": 2.2, "share": None},
}
ROOM_RIG_SOURCE = ("a piece photographed in a room is lit by a window to one side, a broad source a little above it, and filled by the room's walls and a reflector "
                   "on the camera's other side; the wall behind takes the place of a rim light (Hunter, Biver and Fuqua, Light: Science and Magic, 5th ed. 2015, "
                   "ch. 5 and 9 on window light)")
ROOM_AMBIENT_SHARE = 0.05
ROOM_AMBIENT_SOURCE = ("a daylit room's walls and ceiling return a few to ten per cent of the window light deep in the room (daylight factors fall from 5-10 % near "
                       "the window to 1-2 % at the back; CIBSE Lighting Guide 10), so the ambient is far brighter than a dark studio's")
KEY_IRRADIANCE = 0.05
AMBIENT_SHARE = 0.02
AMBIENT_SOURCE = "a studio's walls and ceiling are dark: the ambient is about one fortieth of the key, two stops under the shadow side the fill leaves"
BACKDROPS = {"white": 0.75, "light_grey": 0.42, "grey": 0.2, "dark": 0.04}
BACKDROP_SOURCE = "seamless paper reflectances: white about 75-80 %, light grey about 40 %, mid grey 18-20 %, black about 4 % (makers' data for studio paper rolls; estimate)"
GREY_CARD = 0.18
GREY_CARD_SOURCE = "exposure as an incident meter held at the subject reads it: the irradiance on a card at the subject facing the camera, ISO 2720 with C = 250"


def subject_bounds(objects):
    points = numpy.array([tuple(obj.matrix_world @ Vector(corner)) for obj in objects for corner in obj.bound_box])
    return points.min(axis=0), points.max(axis=0)


def direction(azimuth, elevation):
    turn, rise = math.radians(azimuth), math.radians(elevation)
    return numpy.array([math.sin(turn) * math.cos(rise), -math.cos(turn) * math.cos(rise), math.sin(rise)])


def camera_axes(forward):
    forward = forward / numpy.linalg.norm(forward)
    right = numpy.cross(forward, (0.0, 0.0, 1.0))
    right /= numpy.linalg.norm(right)
    return forward, right, numpy.cross(right, forward)


def fits(corners, eye, forward, lens, fill):
    forward, right, up = camera_axes(forward)
    half = SENSOR / 2.0 / lens
    relative = corners - eye
    depth = relative @ forward
    if numpy.any(depth <= 0.0):
        return False
    return bool(numpy.all(numpy.abs(relative @ right) / depth <= half * fill) and numpy.all(numpy.abs(relative @ up) / depth <= half * fill))


def framing(low, high, azimuth, elevation, lens, fill):
    centre = (low + high) / 2.0
    corners = numpy.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
    toward = direction(azimuth, elevation)
    near, far = 1e-3, 1e4
    for _ in range(60):
        middle = math.sqrt(near * far)
        if fits(corners, centre + toward * middle, -toward, lens, fill):
            far = middle
        else:
            near = middle
    return {"target": centre.tolist(), "location": (centre + toward * far).tolist(), "distance": far, "size": float(numpy.linalg.norm(high - low))}


def sweep(low, high, distance, azimuth):
    size = float(max(high - low))
    floor = float(low[2])
    reach = max(distance * 1.2, size * 3.0)
    radius = max(size * 0.6, reach * 0.25)
    back = float(numpy.linalg.norm((high - low)[:2])) / 2.0 + size * 0.6
    profile = [(-distance * 1.6, 0.0), (back, 0.0)]
    profile += [(back + radius * math.sin(math.pi / 2 * k / SWEEP_STEPS), radius - radius * math.cos(math.pi / 2 * k / SWEEP_STEPS)) for k in range(1, SWEEP_STEPS + 1)]
    profile += [(back + radius, reach * 2.0)]
    side = reach * 2.0
    turn = math.radians(azimuth)
    centre = (low + high) / 2.0
    verts = []
    for depth, height in profile:
        for across in (-side, side):
            x, y = across, depth
            verts.append([float(centre[0] + x * math.cos(turn) - y * math.sin(turn)), float(centre[1] + x * math.sin(turn) + y * math.cos(turn)), floor + height])
    faces = [[2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2] for k in range(len(profile) - 1)]
    return verts, faces


def aimed(location, target):
    look = numpy.asarray(target, dtype=float) - numpy.asarray(location, dtype=float)
    look /= max(float(numpy.linalg.norm(look)), 1e-12)
    tilt = math.degrees(math.acos(max(-1.0, min(1.0, -float(look[2])))))
    turn = math.degrees(math.atan2(-float(look[0]), float(look[1])))
    return [tilt, 0.0, turn]


def irradiance(light, point, normal):
    towards = numpy.asarray(light["location"], dtype=float) - point
    distance = float(numpy.linalg.norm(towards))
    return light["energy"] * max(float(numpy.dot(normal, towards / distance)), 0.0) / (math.pi * distance * distance)


def light_rig(centre, size, camera_azimuth, ratio, rim, rules=None):
    lights = []
    for name, rule in (rules or LIGHTS).items():
        toward = direction(camera_azimuth + rule["azimuth"], rule["elevation"])
        distance = rule["distance"] * size
        location = numpy.asarray(centre) + toward * distance
        share = 1.0 if name == "key" else (1.0 / ratio if name == "fill" else rim)
        energy = KEY_IRRADIANCE * share * math.pi * distance * distance
        lights.append({"type": "area", "name": f"studio_{name}", "location": location.tolist(), "rotation": aimed(location, centre),
                       "size": rule["size"] * size, "energy": energy})
    return lights


def card_irradiance(lights, centre, camera_location, ambient):
    normal = numpy.asarray(camera_location, dtype=float) - numpy.asarray(centre, dtype=float)
    normal /= float(numpy.linalg.norm(normal))
    return sum(irradiance(light, numpy.asarray(centre, dtype=float), normal) for light in lights) + math.pi * ambient
