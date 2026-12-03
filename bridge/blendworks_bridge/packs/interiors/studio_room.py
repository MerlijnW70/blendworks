import math

import numpy

from . import building_standards, interior_masks, floor_build, floor_materials, floor_patterns, interior_age, interior_materials, interior_mesh, joinery_materials, trim_build, wall_materials, wall_wear
from .commands.floor_finish import THICKNESS, board_features, board_settle, board_shrinkage, old_boards, pattern_params
from .commands.trim import SKIRTING_THICKNESS, scuffs
from ..render.studio_rig import SENSOR
from ..render.studio_settings import AUTO_FLOOR

FLOOR, JOINT, WALL, SKIRTING = "studio_floor", "studio_floor_joint", "studio_wall", "studio_skirting"
PARTS = (FLOOR, WALL, SKIRTING)
WALL_THICKNESS = 0.12
WALL_GAP = (0.1, 0.35, 0.6)
WALL_GAP_SOURCE = ("furniture shown in a room or museum stands a hand or two off the wall, 10-60 cm, so the wall shows behind it and the back legs "
                   "clear the skirting (estimate from museum period-room practice); smaller pieces stand closer")
WALL_SOURCE = "an off-white emulsion wall reflects 60-70 % of the light (CIBSE Lighting Guide 10 recommends 50-70 % for walls); warm white, a little yellowed by use"
WALK_OFFSET = 1.0
WALK_SOURCE = "visitors and residents walk past a piece about an arm's length in front of it, wearing a band parallel to the wall (estimate)"
REACH = 3.0
PLASTER_WAVE = 1.6
PLASTER_DEPTH_MM = 1.5
PLASTER_SOURCE = ("hand-floated plaster under paint undulates by a few millimetres over a metre (BS 8000-10 allows 3 mm under a 1.8 m straightedge), "
                  "which grazing light picks out as soft unevenness")
LUMA = (0.2126, 0.7152, 0.0722)
CONTRAST_FLOORS = ("old_oak", "old_pine")
OLD_FLOOR_AGE = 0.6
OLD_FLOOR_SOURCE = "the floor of an old room has been walked for decades since it was last sanded, more than its walls since their last paint (estimate)"
CONTRAST_SOURCE = ("a photographer sets an object against a ground a stop or more apart in tone so its outline reads; of an old oak floor (L* 38-45) and an "
                   "old pine floor (L* 47-53) the one farther from the object's mean albedo (its materials' viewport colours, weighted by area) is laid")
MARGIN = 0.15
CHAIR_SCUFF_TOP = wall_wear.CHAIR_BAND[0]


def plan_frame(low, high, azimuth):
    toward = numpy.array([math.sin(math.radians(azimuth)), -math.cos(math.radians(azimuth))])
    if abs(toward[1]) >= abs(toward[0]):
        inward = numpy.array([0.0, -1.0 if toward[1] < 0.0 else 1.0])
    else:
        inward = numpy.array([-1.0 if toward[0] < 0.0 else 1.0, 0.0])
    along = numpy.array([inward[1], -inward[0]])
    return inward, along


def wall_gap(size):
    least, share, most = WALL_GAP
    return min(max(size * share, least), most)


def wall_height(frame, low, high, depth, lens, elevation):
    centre_z = (low[2] + high[2]) / 2.0
    rise = math.radians(elevation)
    half = math.atan(SENSOR / 2.0 / lens)
    eye = centre_z + frame["distance"] * math.sin(rise)
    across = frame["distance"] * math.cos(rise) + depth
    needed = eye + max(0.0, math.tan(half - rise)) * across + MARGIN
    return max(building_standards.value("ceiling_height"), needed - low[2])


def outline(origin, along, inward, half_length, depth):
    corners = [origin - along * half_length, origin + along * half_length, origin + along * half_length + inward * depth, origin - along * half_length + inward * depth]
    points = [(float(x), float(y)) for x, y in corners]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
    return points if area > 0.0 else list(reversed(points))


def build_floor(ctx, polygon, wall_line, walk, base, species, age, seed, angle):
    request = {"pattern": "planks", "angle": angle, "stagger": building_standards.value("plank_stagger"), "seed": seed}
    params = old_boards(pattern_params(request), species, request)
    params["joint"] += interior_age.amount("board_gap", age) * interior_age.BOARD_GAP_GROWTH
    elements = floor_patterns.lay(polygon, "planks", params)
    surface = floor_materials.wood(ctx, f"{FLOOR}_finish", species, age, seed)
    floor_materials.age_floor(surface, floor_materials.WOODS[species], age, [walk], [], seed, [wall_line])
    joint = interior_materials.preset(ctx, JOINT, floor_materials.FILLED_JOINT)
    groove = 1
    lift = interior_age.amount("board_lift", age) * interior_age.BOARD_LIFT
    nails, features = board_features(ctx, FLOOR, species)
    obj, _ = floor_build.build(ctx, FLOOR, elements, base - THICKNESS["planks"], THICKNESS["planks"], 0.12, lift, seed, [surface, joint] + nails, groove,
                                board_shrinkage(age, params["width"]), board_settle(age), {"outline": polygon, "depth": floor_build.FILL_DEPTH}, features)
    return obj, len(elements)


def build_wall(ctx, origin, along, inward, half_length, base, height, polygon, colour, age, seed, furniture):
    builder = interior_mesh.Builder()
    centre = numpy.append(origin - inward * WALL_THICKNESS / 2.0, base + height / 2.0)
    axes = (tuple(numpy.append(along, 0.0)), tuple(numpy.append(inward, 0.0)), (0.0, 0.0, 1.0))
    builder.box(tuple(centre), axes, (half_length, WALL_THICKNESS / 2.0, height / 2.0))
    tinted = wall_wear.discoloured(colour, age)
    material = wall_materials.paint(ctx, f"{WALL}_paint", tinted)
    interior_masks.relief(material, PLASTER_WAVE, PLASTER_DEPTH_MM)
    wear = wall_wear.age_walls(material, {"clear": polygon}, {"openings": {}, "height": base + height}, "studio", age, seed, tinted, furniture)
    obj = builder.to_object(ctx, WALL, [material])
    interior_mesh.metre_uvs(obj.data)
    return obj, wear


def build_skirting(ctx, wall_line, base, age, seed, contacts):
    material = joinery_materials.paint(ctx, f"{SKIRTING}_paint", age)
    scuffs(material, base, contacts, joinery_materials.PAINT, age, seed)
    joinery_materials.up_facing_dust(material, age, 0.6)
    builder = interior_mesh.Builder()
    profile = trim_build.skirting_profile(building_standards.value("skirting_height"), SKIRTING_THICKNESS)
    trim_build.sweep(builder, {"points": wall_line, "closed": False}, profile, base, 0)
    obj = builder.to_object(ctx, SKIRTING, [material])
    interior_mesh.metre_uvs(obj.data)
    return obj


def luminance(colour):
    return sum(weight * value for weight, value in zip(LUMA, colour[:3]))


def subject_luminance(objects):
    total, weight = 0.0, 0.0
    for obj in objects:
        slots = [slot.material for slot in obj.material_slots]
        for polygon in obj.data.polygons:
            material = slots[polygon.material_index] if polygon.material_index < len(slots) else None
            if material is None:
                continue
            area = polygon.area * abs(obj.matrix_world.determinant()) ** (2.0 / 3.0)
            total += luminance(material.diffuse_color) * area
            weight += area
    return total / weight if weight > 0.0 else None


def floor_tone(species):
    colours = floor_materials.WOODS[species]
    return luminance([(a + b) / 2.0 for a, b in zip(colours["light_color"], colours["dark_color"])])


def contrasting_floor(objects):
    subject = subject_luminance(objects)
    if subject is None or subject <= 0.0:
        return CONTRAST_FLOORS[0]
    return max(CONTRAST_FLOORS, key=lambda species: abs(math.log(floor_tone(species) / subject)))


def room_set(ctx, objects, low, high, frame, azimuth, args):
    low, high = numpy.asarray(low, dtype=float), numpy.asarray(high, dtype=float)
    size = float(max(high - low))
    inward, along = plan_frame(low, high, azimuth)
    centre = (low[:2] + high[:2]) / 2.0
    half_depth = float(abs(inward[0]) * (high[0] - low[0]) + abs(inward[1]) * (high[1] - low[1])) / 2.0
    gap = wall_gap(size)
    depth = half_depth + gap
    origin = centre - inward * depth
    half_length = REACH * (frame["distance"] + depth) + size
    floor_depth = frame["distance"] * 1.6 + depth + size
    base = float(low[2])
    polygon = outline(origin, along, inward, half_length, floor_depth)
    wall_line = [tuple(map(float, origin - along * half_length)), tuple(map(float, origin + along * half_length))]
    walk_at = origin + inward * (depth + half_depth + WALK_OFFSET)
    walk = [tuple(map(float, walk_at - along * half_length)), tuple(map(float, walk_at + along * half_length))]
    age = interior_age.LIVED_IN
    seed = args.get("seed", 0)
    height = wall_height(frame, low, high, depth, args["lens"], args["elevation"])
    angle = math.degrees(math.atan2(along[1], along[0]))
    furniture = [tuple(map(float, centre))] if high[2] - base >= CHAIR_SCUFF_TOP else []
    species = contrasting_floor(objects) if args["floor"] == AUTO_FLOOR else args["floor"]
    floor, boards = build_floor(ctx, polygon, wall_line, walk, base, species, OLD_FLOOR_AGE, seed, angle)
    wall, wear = build_wall(ctx, origin, along, inward, half_length, base, height, polygon, args["wall_color"], age, seed, furniture)
    contacts = [(float(origin[0]), float(origin[1]), base)] if furniture else []
    skirting = build_skirting(ctx, wall_line, base, age, seed, contacts)
    return {
        "parts": [floor.name, wall.name, skirting.name],
        "report": {"setting": "room", "wall_gap": round(gap, 4), "wall_height": round(height, 3), "boards": boards, "floor": species,
                   "wall_normal": [round(float(value), 3) for value in inward], "age": interior_age.report(age), "walls": wear,
                   "floor_age": interior_age.report(OLD_FLOOR_AGE),
                   "sources": {"plaster": PLASTER_SOURCE, "floor": CONTRAST_SOURCE, "floor_age": OLD_FLOOR_SOURCE, "boards": floor_materials.OLD_BOARDS_SOURCE, "wall_gap": WALL_GAP_SOURCE, "wall": WALL_SOURCE, "walk": WALK_SOURCE,
                               "standards": building_standards.describe(("plank_width", "plank_length", "skirting_height", "ceiling_height"))}},
    }
