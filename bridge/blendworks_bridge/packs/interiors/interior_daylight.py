"""Daylight in rooms: sky portals over every window, and the interior illuminance measured on the EN 17037 reference
plane by casting rays through the openings (glazing passed with its transmittance), plus the internally reflected
component by the BRE split-flux formula."""

import json
import math
import statistics

import bpy
from mathutils import Matrix, Vector

from . import building_standards, room_plan
from ..render import world_background

PORTAL_GAP = 0.01
LUMA = (0.2126, 0.7152, 0.0722)
HEADROOM = 4.0
LARGEST_PULL = 0.5
SPLIT_FLUX_C = ((0.0, 39.0), (10.0, 35.0), (20.0, 31.0), (30.0, 25.0), (40.0, 20.0), (50.0, 14.0), (60.0, 10.0), (90.0, 0.0))
OBSTRUCTION_STEP = 5.0
SUN_SAMPLES = 5
REFLECTANCE = {"floor": 0.2, "walls": 0.5, "ceiling": 0.7}
GROUND_REFLECTANCE = 0.2
GOLDEN = math.pi * (3.0 - math.sqrt(5.0))


def portal_matrix(opening, thickness):
    ux, uy = opening["direction"]
    nx, ny = opening["inward"]
    centre = Vector((opening["centre"][0] - nx * (thickness / 2.0 + PORTAL_GAP), opening["centre"][1] - ny * (thickness / 2.0 + PORTAL_GAP),
                     opening["sill"] + opening["height"] / 2.0))
    x_axis, y_axis, z_axis = Vector((ux, uy, 0.0)), Vector((0.0, 0.0, 1.0)), Vector((-nx, -ny, 0.0))
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x, centre.x),
        (x_axis.y, y_axis.y, z_axis.y, centre.y),
        (x_axis.z, y_axis.z, z_axis.z, centre.z),
        (0.0, 0.0, 0.0, 1.0),
    ))


def add_portal(ctx, name, opening):
    """A Cycles portal the size of the opening just outside it, emitting into the room: it guides sky samples through
    the window."""
    existing = bpy.data.objects.get(name)
    if existing is not None:
        data = existing.data
        bpy.data.objects.remove(existing)
        if data.users == 0:
            bpy.data.lights.remove(data)
    light = bpy.data.lights.new(name, "AREA")
    light.shape = "RECTANGLE"
    light.size = opening["width"]
    light.size_y = opening["height"]
    light.cycles.is_portal = True
    obj = bpy.data.objects.new(name, light)
    ctx.scene.collection.objects.link(obj)
    obj.matrix_world = portal_matrix(opening, opening["thickness"])
    return obj


def hemisphere(count):
    """Cosine-weighted directions on the upper hemisphere in a Fibonacci spiral, so E = pi * mean radiance."""
    directions = []
    for index in range(count):
        share = (index + 0.5) / count
        radius = math.sqrt(share)
        angle = index * GOLDEN
        directions.append(Vector((radius * math.cos(angle), radius * math.sin(angle), math.sqrt(max(0.0, 1.0 - share)))))
    return directions


def grid(outline, step, margin):
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    points = []
    columns, rows = max(1, int((max(xs) - min(xs)) / step)), max(1, int((max(ys) - min(ys)) / step))
    for i in range(columns):
        for j in range(rows):
            point = (min(xs) + (i + 0.5) * (max(xs) - min(xs)) / columns, min(ys) + (j + 0.5) * (max(ys) - min(ys)) / rows)
            if room_plan.inside(point, outline) and room_plan.distance_to_outline(point, outline) >= margin:
                points.append(point)
    return points


def sky_settings(world):
    """The sky the sky and weather commands stored on the world, or None without one."""
    if world is None or not isinstance(world.get(world_background.SKY_PROPERTY), str):
        return None
    return json.loads(world[world_background.SKY_PROPERTY])


def luminance(rgb):
    return sum(weight * value for weight, value in zip(LUMA, rgb))


def sun_direction(elevation, azimuth):
    """Unit vector towards the sun: azimuth clockwise from north (+Y) towards east (+X)."""
    e, a = math.radians(elevation), math.radians(azimuth)
    return Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))


def outdoor(scene):
    settings = sky_settings(scene.world)
    if settings is None:
        return None
    elevation = settings["elevation"]
    sun_normal = luminance(settings["sun_rgb"])
    sky = luminance(settings["sky_irradiance"])
    direction = sun_direction(elevation, settings["azimuth"])
    return {"sky": sky, "sun_normal": sun_normal if elevation > 0.0 else 0.0, "sun": direction,
            "global": sky + sun_normal * max(math.sin(math.radians(elevation)), 0.0)}


def point_illuminance(tracer, origin, light, directions):
    sky_radiance = light["sky"] / math.pi
    ground_radiance = GROUND_REFLECTANCE * light["global"] / math.pi
    total = 0.0
    for direction in directions:
        escaped, carried, _ = tracer.trace(origin, direction)
        if escaped:
            total += (sky_radiance if direction.z >= 0.0 else ground_radiance) * carried
    diffuse = math.pi * total / len(directions)
    sun = 0.0
    if light["sun_normal"] > 0.0:
        escaped, carried, _ = tracer.trace(origin, light["sun"])
        sun = light["sun_normal"] * light["sun"].z * carried if escaped else 0.0
    return diffuse, sun


def reflectance(material, fallback):
    """Diffuse reflectance of a surface: the luminance of its material's base colour, or the CIBSE typical value."""
    if material is None:
        return fallback
    colour = material.diffuse_color
    return min(max(0.2126 * colour[0] + 0.7152 * colour[1] + 0.0722 * colour[2], 0.02), 0.95)


def surfaces(room):
    """Reflectances of the room's floor (its finish when laid), walls and ceiling, from their materials."""
    def first_material(name):
        obj = bpy.data.objects.get(name) if name else None
        return obj.material_slots[0].material if obj is not None and obj.material_slots else None

    floor_name = room.get("finish", {}).get("object") or room.get("floor")
    return {"floor": reflectance(first_material(floor_name), REFLECTANCE["floor"]),
            "walls": reflectance(bpy.data.materials.get(room.get("wall_material", "")), REFLECTANCE["walls"]),
            "ceiling": reflectance(first_material(room.get("ceiling")), REFLECTANCE["ceiling"])}


def highlight_pull(median, patch):
    """Stops the exposure comes down so a sun patch on the floor sits at most HEADROOM stops above the room's light,
    where the view transform still keeps its texture, as an interior photographer exposes for the highlights; never
    more than LARGEST_PULL stops, so the room itself stays the subject."""
    if patch <= 0.0 or median <= 0.0:
        return 0.0
    return min(LARGEST_PULL, max(0.0, math.log2(patch / median) - HEADROOM))


def skylight(scene):
    """The colour of the light that fills a room away from the sun patches: the sky's, for an interior white balance
    that leaves direct sun warm against it."""
    settings = sky_settings(scene.world)
    if settings is None:
        return None
    rgb = [float(value) for value in settings["sky_irradiance"]]
    return {"rgb": rgb, "source": "sky", "illuminance": luminance(rgb)}


def obstruction_angle(tracer, opening):
    """Angle above the horizon of the obstructions outside a window, seen from the middle of its outer face."""
    nx, ny = opening["inward"]
    origin = Vector((opening["centre"][0] - nx * (opening["thickness"] / 2.0 + 0.05), opening["centre"][1] - ny * (opening["thickness"] / 2.0 + 0.05),
                     opening["sill"] + opening["height"] / 2.0))
    angle = 0.0
    while angle < 90.0:
        direction = Vector((-nx * math.cos(math.radians(angle)), -ny * math.cos(math.radians(angle)), math.sin(math.radians(angle))))
        if tracer.trace(origin, direction)[0]:
            return angle
        angle += OBSTRUCTION_STEP
    return 90.0


def sky_coefficient(angle):
    """The split-flux C for an obstruction angle (BRE Digest 310): 39 for an open sky, falling as buildings and
    trees across the way rise."""
    for (a0, c0), (a1, c1) in zip(SPLIT_FLUX_C, SPLIT_FLUX_C[1:]):
        if angle <= a1:
            return c0 + (c1 - c0) * (angle - a0) / (a1 - a0)
    return 0.0


def sunlit_reflectance(tracer, windows, light, fallback):
    """Reflectance of what the sun lands on inside: rays along the sun through points of each window, the surface
    each first meets (floor, table, rug) giving its reflectance."""
    found = []
    inward = -light["sun"]
    for opening in windows:
        ux, uy = opening["direction"]
        nx, ny = opening["inward"]
        for i in range(SUN_SAMPLES):
            for j in range(SUN_SAMPLES):
                a = (i + 0.5) / SUN_SAMPLES - 0.5
                u = (j + 0.5) / SUN_SAMPLES
                start = Vector((opening["centre"][0] + ux * a * opening["width"] - nx * (opening["thickness"] / 2.0 + 0.05),
                                opening["centre"][1] + uy * a * opening["width"] - ny * (opening["thickness"] / 2.0 + 0.05),
                                opening["sill"] + u * opening["height"]))
                if not tracer.trace(start, light["sun"])[0]:
                    continue
                material, location = tracer.material_at(start, inward)
                depth = None if location is None else (location.x - opening["centre"][0]) * nx + (location.y - opening["centre"][1]) * ny
                if material is not None and depth > opening["thickness"] / 2.0 + 0.05:
                    found.append(reflectance(material, fallback))
    return sum(found) / len(found) if found else fallback


def split_flux(room, openings, height, light, tracer=None):
    """BRE internally reflected component: the sky's share as a daylight factor 0.85 W / (A (1 - R)) (C Rfw + 5 Rcw),
    plus the sunlight that enters, is first reflected by what it lands on and then spread by the same flux balance."""
    windows = [o for o in openings if o["kind"] == "window"]
    transmittance = building_standards.value("glazing_transmittance")
    glazing = sum(o["width"] * o["height"] for o in windows) * transmittance
    floor = room_plan.signed_area(room["clear"])
    perimeter = sum(math.dist(a, b) for a, b in room_plan.wall_segments(room["clear"]))
    walls = perimeter * height
    area = 2.0 * floor + walls
    found = surfaces(room)
    mean = (floor * found["floor"] + floor * found["ceiling"] + walls * found["walls"]) / area
    lower = (floor * found["floor"] + walls * 0.5 * found["walls"]) / (floor + walls * 0.5)
    upper = (floor * found["ceiling"] + walls * 0.5 * found["walls"]) / (floor + walls * 0.5)
    coefficient = SPLIT_FLUX_C[0][1]
    if tracer is not None and windows:
        weights = [o["width"] * o["height"] for o in windows]
        coefficient = sum(w * sky_coefficient(obstruction_angle(tracer, o)) for w, o in zip(weights, windows)) / sum(weights)
    sky = 0.85 * glazing / (area * (1.0 - mean)) * (coefficient * lower + 5.0 * upper) / 100.0 * light["sky"]
    sun_flux = 0.0
    for opening in windows:
        facing = -(light["sun"].x * opening["inward"][0] + light["sun"].y * opening["inward"][1])
        if tracer is not None and facing > 0.0:
            nx, ny = opening["inward"]
            outside = Vector((opening["centre"][0] - nx * (opening["thickness"] / 2.0 + 0.05), opening["centre"][1] - ny * (opening["thickness"] / 2.0 + 0.05),
                              opening["sill"] + opening["height"] / 2.0))
            if not tracer.trace(outside, light["sun"])[0]:
                continue
        sun_flux += light["sun_normal"] * transmittance * opening["width"] * opening["height"] * max(facing, 0.0)
    first = sunlit_reflectance(tracer, windows, light, found["floor"]) if tracer is not None else found["floor"]
    return sky + sun_flux * first / (area * (1.0 - mean)), coefficient


def measure_room(tracer, room, openings, height, light, step, rays):
    plane = building_standards.value("reference_plane")
    directions = hemisphere(rays)
    values, sunlit, patches = [], 0, []
    for x, y in grid(room["clear"], step, min(0.5, step / 2.0)) or [tuple(map(lambda v: sum(v) / len(v), zip(*room["clear"])))]:
        diffuse, sun = point_illuminance(tracer, Vector((x, y, plane)), light, directions)
        values.append(diffuse + sun)
        sunlit += sun > 0.0
        if sun > 0.0:
            patches.append(diffuse + sun)
    reflected, coefficient = split_flux(room, openings, height, light, tracer)
    values = [value + reflected for value in values]
    patch = statistics.median([value + reflected for value in patches]) if patches else 0.0
    return {"points": len(values), "median": statistics.median(values), "mean": statistics.fmean(values), "minimum": min(values),
            "maximum": max(values), "sunlit_share": sunlit / len(values), "reflected": reflected, "sky_coefficient": coefficient, "sun_patch": patch,
            "daylight_factor": statistics.median(values) / light["sky"] if light["sky"] > 0.0 else 0.0}
