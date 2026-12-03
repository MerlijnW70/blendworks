import math

import numpy

SENSOR_WIDTH = 36.0
ASPECT = 16.0 / 9.0
STUDIO_SOURCE = ("museum and catalogue glass photography: camera 5-15 degrees above the rim so it reads as a thin ellipse, an 85-105 mm lens, "
                 "the piece about three quarters of the frame height and a little off centre, lit from behind and the sides against a dark field")
SWEEP_STEPS = 24
LIGHTINGS = ("dark_field", "soft_front", "sparkle")
SPARKLE_SOURCE = "cut-crystal product photography: one small hard key low at the side and behind, like window sun, throws the caustic fan of the cuts beside the piece and flashes coloured fire in the facets; a large soft box above sets the overall look"
SOFT_FRONT_SOURCE = "catalogue photography of coloured, cased and opal glass: a tall narrow strip box in front and to one side of the camera shows the body colour and the opal layer as a clean vertical highlight, the strips behind keep the edges"


def subject_bounds(objects):
    points = []
    for obj in objects:
        for corner in obj.bound_box:
            points.append(obj.matrix_world @ __import__("mathutils").Vector(corner))
    points = numpy.array([tuple(point) for point in points])
    return points.min(axis=0), points.max(axis=0)


def framing(low, high, elevation, lens, fill):
    height = float(high[2] - low[2])
    width = float(max(high[0] - low[0], high[1] - low[1]))
    centre = (low + high) / 2.0
    vertical = 2.0 * math.atan(SENSOR_WIDTH / ASPECT / 2.0 / lens)
    seen = height * math.cos(math.radians(elevation)) + width * math.sin(math.radians(elevation))
    distance = seen / fill / 2.0 / math.tan(vertical / 2.0)
    angle = math.radians(elevation)
    location = centre + distance * numpy.array([0.0, -math.cos(angle), math.sin(angle)])
    return {"target": centre.tolist(), "location": location.tolist(), "distance": distance, "height": height, "width": width}


def sweep_backdrop(distance, height):
    reach = max(distance * 0.6, height * 3.0)
    radius = reach * 0.4
    back = reach * 0.35
    profile = [(-distance * 1.5, 0.0)]
    profile += [(back + radius * math.sin(math.pi / 2 * i / SWEEP_STEPS), radius - radius * math.cos(math.pi / 2 * i / SWEEP_STEPS)) for i in range(SWEEP_STEPS + 1)]
    profile += [(back + radius, reach * 3.0)]
    side = reach * 2.5
    verts, faces = [], []
    for y, z in profile:
        verts.append([-side, y, z])
        verts.append([side, y, z])
    for index in range(len(profile) - 1):
        faces.append([2 * index, 2 * index + 1, 2 * index + 3, 2 * index + 2])
    return verts, faces


def key_light(centre, size):
    x, y, z = (float(value) for value in centre)
    return dict(type="area", name="soft_key", location=[x - size * 2.4, y - size * 2.4, z + size * 0.4], rotation=[90.0, 0.0, -45.0],
                size=size * 0.45, length=size * 4.0, energy=40.0 * size ** 2 / 0.0144)


def aimed(location, target):
    direction = numpy.asarray(target, dtype=float) - numpy.asarray(location, dtype=float)
    direction /= max(float(numpy.linalg.norm(direction)), 1e-12)
    tilt = math.degrees(math.acos(max(-1.0, min(1.0, -float(direction[2])))))
    turn = math.degrees(math.atan2(-float(direction[0]), float(direction[1])))
    return [tilt, 0.0, turn]


def sparkle_lights(centre, size):
    x, y, z = (float(value) for value in centre)
    key = [x - size * 2.2, y + size * 1.0, z + size * 2.4]
    return [
        dict(type="spot", name="spark_key", location=key, rotation=aimed(key, centre), size=size * 0.01, energy=150.0 * size ** 2 / 0.0144, spot_angle=150.0),
        dict(type="area", name="soft_top", location=[x + size * 0.5, y - size * 1.5, z + size * 3.0], rotation=aimed([x + size * 0.5, y - size * 1.5, z + size * 3.0], centre),
             size=size * 3.0, energy=4.0 * size ** 2 / 0.0144),
    ]


def light_rig(centre, height, width, lighting="dark_field"):
    size = max(height, width)
    z = float(centre[2])
    strip = {"size": size * 0.35, "length": size * 4.0, "energy": 30.0 * size ** 2 / 0.0144}
    side = size * 3.2
    behind = size * 1.6
    return [
        dict(type="area", name="strip_left", location=[float(centre[0]) - side, float(centre[1]) + behind, z], rotation=[0.0, -90.0, -35.0],
             size=strip["size"], length=strip["length"], energy=strip["energy"]),
        dict(type="area", name="strip_right", location=[float(centre[0]) + side, float(centre[1]) + behind, z], rotation=[0.0, 90.0, 35.0],
             size=strip["size"], length=strip["length"], energy=strip["energy"]),
        dict(type="area", name="back_glow", location=[float(centre[0]), float(centre[1]) + size * 0.6, size * 0.6], rotation=[35.0, 0.0, 0.0],
             size=size * 2.5, energy=(2.0 if lighting == "sparkle" else 10.0) * size ** 2 / 0.0144),
        dict(type="area", name="top_rim", location=[float(centre[0]), float(centre[1]) + size * 1.2, z + size * 2.5], rotation=[-25.0, 0.0, 0.0],
             size=size * 2.0, energy=1.0 * size ** 2 / 0.0144),
    ] + ([key_light(centre, size)] if lighting == "soft_front" else []) + (sparkle_lights(centre, size) if lighting == "sparkle" else [])
