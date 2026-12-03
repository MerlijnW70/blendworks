import math
from collections import namedtuple
import random

import bmesh
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ..materials.timber_finish import ABRASION_REFERENCE_UM
from ..materials.use_dose import HAND_SOILING_YEARS, LACQUER_WEAR_YEARS, saturating
from ..materials.timber_species import species
from .wood_joinery import ring_distance

DAYS = 365.0
Use = namedtuple("Use", "wear grime patina knocks abrasion scuff dust")
FILM_YEARS = 35.0
CHECK_YEARS = 60.0
SHRINK_YEARS = 20.0
IN_SERVICE_SHARE = 0.14
SHRINK_SOURCE = "radial shrinkage green to oven-dry (Wood Handbook, FPL-GTR-282, table 4-3) times the in-service fall from about 12 to 8 % moisture of a heated house, 4/28 of the range (Hoadley, Understanding Wood, 2000)"
FACING_FROM = 0.4
FLOOR_FACING = (0.0, 0.0, -1.0)
FLOOR_FROM = -0.15
FLOOR_FULL = 0.35
FACING_FULL = 0.9
REACH_FLOOR = 1e-4
REACH_OFFSET = 0.0015
REACH_SLACK = 0.002
REFERENCE_HARDNESS = 5000.0
CREVICE = 0.006
CREVICE_SOILING = 0.6
CONTACTS = {
    "hand": {"abrasion": 0.3, "soiling": 1.0, "knocks": 0.0, "grit": 0.0, "source": "hands leave sebum and dirt and rub lightly: handled rails darken and polish (Hon and Minemura 2001; interior_age hand soiling)"},
    "body": {"abrasion": 1.0, "soiling": 0.2, "knocks": 0.0, "grit": 0.15, "source": "clothing slides on the seat front and arm tops: the finish wears through first there; cloth carries less dirt than a hand or a shoe and burnishes as it soils, so a sat-on seat goes paler and smoother (estimate: a fifth of a hand's soiling)"},
    "heel": {"abrasion": 1.0, "soiling": 0.6, "knocks": 1.0, "grit": 1.0, "source": "shoe heels rest and scrape on the front stretchers: grit wears and dents them"},
    "object": {"abrasion": 0.15, "soiling": 0.05, "knocks": 0.4, "grit": 0.4, "source": "cups, books and keys are set down and slid across a top: grit under them cuts fine scratches and a dropped one dents it, with little skin grime (estimate)"},
    "floor": {"abrasion": 0.4, "soiling": 0.8, "knocks": 0.6, "grit": 1.0, "source": "feet drag on the floor and bump furniture"},
}
FINISH_WEAR = {"raw": 1.4, "scrubbed": 1.4, "soap": 1.3, "wax": 1.1, "oil": 1.0, "varnish": 0.7, "lacquer": 0.8}
GRIT_SOURCE = "grit carried by shoes and the floor cuts scratches; hands and clothing carry little grit and burnish instead (estimate)"
GRIME_REMOVAL = 1.0
SEALED = ("varnish", "lacquer", "oil", "wax")
OPEN_REMOVAL = 0.25
FLOOR_SOURCE = "feet stand and roll on the floor more than they slide: a chair foot dragged a few times a day loses about 1-3 mm in fifty years (estimate from worn chair feet and rocker runners), so a floor touch abrades 0.4 of a sliding touch"
OPEN_REMOVAL_SOURCE = "on bare wood the dirt soaks into the open cells below the surface the rubbing reaches, so use carries off only a quarter as much of it as from a sealed film (estimate)"
WASHED = {"soap": 0.35, "scrubbed": 0.1}
WASHED_SOURCE = "soaped and scrubbed wood is washed again and again, which carries off most of the handling grime a sealed or oiled surface keeps; scrubbing with soda and sand also takes off the dirty surface itself, so a scrubbed top keeps a tenth (Danish soap care; farmhouse scrubbing; estimate)"
DUST_RUBBED_UM = 10.0
GRIME_REMOVAL_SOURCE = "the rubbing that deposits dirt also carries it off: grime settles to the share soiling holds against abrasion, dark on handled rails, light on seat fronts worn by clothing (estimate)"
SETTLING_YEARS = 30.0
OPEN_FINISHES = {"raw": 0.65, "scrubbed": 0.1, "soap": 0.08, "wax": 0.15, "oil": 0.12}
SEALED_SETTLING = 0.06
SETTLING_SOURCE = ("dust settles and household grime is wiped into every surface, most on the up-facing ones; open bare wood holds it in its pores and greys and "
                   "darkens over decades, a film finish sheds most of it; scrubbed and soaped surfaces are washed clean again and again (conservators' descriptions of country furniture; rates are estimates)")
WEAR_SPACING = 0.04
REFINE_PASSES = 8
WEAR_SPACING_SOURCE = "hands, seats and heels touch patches 5-20 cm across, so the surface that carries the doses is sampled at 40 mm or finer before they are written; finer sampling would multiply a chair's triangles; only edges between quads are split, so the grid stays closed"
CONFORM = 0.006
EXPOSURE_RANGE = (0.3, 3.0)
RECESS_CURVATURE = 100.0
RECESS_SOURCE = ("dust and the wax and polish rubbed over a piece pack into coves, quirks and inside corners that a cloth or hand cannot reach, so a "
                 "recess as tight as 1 cm radius holds as much dirt as a joint's crevice (conservators' descriptions of old turnings; estimate of the radius)")
EXPOSURE_SOURCE = ("skin, cloth and shoe leather give a few millimetres, so a rubbing contact presses hardest on what stands proud: arrises, rings of a turning "
                   "and the crown of a rail wear through first while hollows and coves keep their finish and gather the dirt the rubbing pushes off the high "
                   "spots (Flexner 2005 on wear through on edges; conservators' descriptions of handled chairs); the pressure grows as exp(curvature x 6 mm), "
                   "an estimate of how far the contact gives; knocks land on what stands proud the same way, so arrises bruise")
DEPOSIT_FULL = 1.0
DEPOSIT_YEARS = 60.0
DEPOSIT_SHELTER = 0.6
DEPOSIT_RUBBED_UM = 20.0
DEPOSIT_HELD = {"oil": 1.0, "wax": 0.5, "raw": 1.0, "soap": 0.2, "scrubbed": 0.05}
FILM_HOLDS = 0.6
DEPOSIT_SOURCE = ("a surface nobody cleans gathers a grime layer, soot and dust bound into the oxidising oil or wax with skin oil from handling, which "
                  "conservators' surface cleaning of old furniture lifts as a brown-grey layer; over a century it darkens an oiled surface by roughly 10-20 L* "
                  "(estimate from descriptions of cleaning tests on old finishes); undersides and recesses that no cloth reaches hold the most, and wherever use "
                  "rubs the surface the layer is kept thin, so rubbed high spots stay lighter; a hard film holds less of it, wax is buffed and renewed, which lifts half of it, and soaped or scrubbed wood is washed clean")
BEARING_BAND = 0.002
BEARING_SOURCE = "a foot's bearing face presses on the floor and is worn flat by it, never knocked into a dent that would lift the piece off the floor"
DAILY_USE_EVENTS = 4.0
DAILY_USE_SOURCE = ("the cited wear-through of a seat front in eight years counts days of use, and a chair in daily use is sat on or its rails handled "
                    "about four times a day, so four touches make one day of use; counting each touch as a day wore seats a millimetre or more deep in "
                    "forty years and wore through even the corners nobody sits on (estimate of the touches per day)")
ROOM_LIGHT_SHARE = 0.05
ROOM_LIGHT_SOURCE = ("a lit room's daylight factor averages 2-5 % and reaches 10-20 % within a metre of the window (BRE Digest 309; CIBSE LG10 daylighting "
                     "guide), and window glass and indoor lamps pass little of the ultraviolet that drives most of wood's colour change (Hon and Minemura "
                     "2001), so a piece standing in a room takes about a twentieth of the light dose of one in a sunny window (estimate)")
DENTS_PER_YEAR = 0.8
DENT_DEPTH = (0.0002, 0.0006)
DENT_RADIUS = (0.002, 0.005)


def smoothstep_array(low, high, values):
    t = numpy.clip((values - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def kernel(distance, radius):
    return numpy.exp(-(distance / radius) ** 2)


def reached(points, normals, weight, target, tree):
    if tree is None:
        return weight
    out = weight.copy()
    goal = Vector(target)
    for index in numpy.nonzero(weight > REACH_FLOOR)[0]:
        start = Vector(points[index]) + Vector(normals[index]) * REACH_OFFSET
        towards = goal - start
        distance = towards.length
        if distance <= REACH_SLACK:
            continue
        direction = towards.normalized()
        location, normal, _, travelled = tree.ray_cast(start, direction, distance + REACH_SLACK)
        if location is None:
            continue
        if normal.dot(direction) > 0.0 or travelled < distance - REACH_SLACK:
            out[index] = 0.0
    return out


def convexity(points, normals, edges):
    total = numpy.zeros(len(points))
    count = numpy.zeros(len(points))
    if len(edges):
        a, b = edges[:, 0], edges[:, 1]
        span = points[a] - points[b]
        length2 = numpy.maximum(numpy.einsum("ij,ij->i", span, span), 1e-12)
        numpy.add.at(total, a, 2.0 * numpy.einsum("ij,ij->i", normals[a], span) / length2)
        numpy.add.at(total, b, -2.0 * numpy.einsum("ij,ij->i", normals[b], span) / length2)
        numpy.add.at(count, a, 1.0)
        numpy.add.at(count, b, 1.0)
    return total / numpy.maximum(count, 1.0)


def exposure_of(points, normals, edges):
    return numpy.clip(numpy.exp(convexity(points, normals, edges) * CONFORM), *EXPOSURE_RANGE)


def contact_doses(points, normals, contacts, years, floor_z, tree=None, exposure=None):
    abrasion = numpy.zeros(len(points))
    soiling = numpy.zeros(len(points))
    knocks = numpy.zeros(len(points))
    grit = numpy.zeros(len(points))
    for contact in contacts:
        kind = CONTACTS[contact["kind"]]
        if contact["kind"] == "floor":
            weight = kernel(numpy.maximum(points[:, 2] - floor_z, 0.0), contact.get("radius", 0.01))
            weight = weight * smoothstep_array(FLOOR_FROM, FLOOR_FULL, normals @ numpy.asarray(contact.get("facing", FLOOR_FACING), dtype=float))
        else:
            weight = kernel(numpy.linalg.norm(points - numpy.asarray(contact["point"]), axis=1), contact["radius"])
            if contact.get("facing") is not None:
                facing = numpy.asarray(contact["facing"], dtype=float)
                weight = weight * smoothstep_array(FACING_FROM, FACING_FULL, normals @ (facing / max(numpy.linalg.norm(facing), 1e-9)))
                source = numpy.asarray(contact["point"], dtype=float) + facing / max(numpy.linalg.norm(facing), 1e-9) * contact["radius"]
                weight = reached(points, normals, weight, source, tree)
        events = contact.get("per_day", 1.0) * DAYS * years * weight
        abrasion += events * kind["abrasion"] * (1.0 if exposure is None else exposure)
        soiling += events * kind["soiling"]
        knocks += events * kind["knocks"] * (1.0 if exposure is None else exposure)
        grit += events * kind["abrasion"] * kind["grit"]
    return abrasion, soiling, knocks, grit


def crevice_share(points, rings):
    mouths, radii = rings
    if not mouths:
        return numpy.zeros(len(points))
    return kernel(ring_distance(points, mouths, radii), CREVICE)


def settled(normals, years, finish):
    open_surface = OPEN_FINISHES.get(finish, SEALED_SETTLING)
    facing = 0.6 + 0.4 * numpy.clip(normals[:, 2], 0.0, 1.0)
    return open_surface * facing * (1.0 - math.exp(-max(years, 0.0) / SETTLING_YEARS))


def light_share(normals, light):
    direction = numpy.asarray(light.get("direction", (0.0, 0.0, 1.0)), dtype=float)
    direction = direction / max(numpy.linalg.norm(direction), 1e-9)
    sky = 0.5 + 0.5 * normals[:, 2]
    sun = numpy.maximum(normals @ direction, 0.0)
    return light.get("share", ROOM_LIGHT_SHARE) * (0.4 * sky + 0.6 * sun)


def deposition(normals, recess, depth, years, finish):
    sheltered = numpy.maximum(recess, numpy.clip(-normals[:, 2], 0.0, 1.0))
    layer = DEPOSIT_FULL * (1.0 - math.exp(-max(years, 0.0) / DEPOSIT_YEARS)) * DEPOSIT_HELD.get(finish, FILM_HOLDS)
    return layer * (1.0 - DEPOSIT_SHELTER + DEPOSIT_SHELTER * sheltered) * numpy.exp(-depth / DEPOSIT_RUBBED_UM)


def aged(points, normals, contacts, light, years, floor_z, species_name, finish, rings, tree=None, tolerance=1.0, exposure=None, cleaned=False):
    abrasion, soiling, knocks, grit = contact_doses(points, normals, contacts, years, floor_z, tree, exposure)
    sensitivity = REFERENCE_HARDNESS / species(species_name).hardness * FINISH_WEAR.get(finish, 1.0)
    worn_days = abrasion * sensitivity / DAILY_USE_EVENTS
    wear = numpy.array([saturating(dose, DAYS * LACQUER_WEAR_YEARS * tolerance) for dose in worn_days])
    depth = worn_days / (DAYS * LACQUER_WEAR_YEARS * tolerance) * ABRASION_REFERENCE_UM
    scuff = grit / numpy.maximum(abrasion, 1e-9)
    recess = numpy.zeros(len(points)) if exposure is None else numpy.clip(-numpy.log(exposure) / (CONFORM * RECESS_CURVATURE), 0.0, 1.0)
    crevice = numpy.maximum(crevice_share(points, rings), recess) * CREVICE_SOILING * min(years / HAND_SOILING_YEARS, 1.0)
    kept = soiling / numpy.maximum(soiling + abrasion * GRIME_REMOVAL * (1.0 if finish in SEALED else OPEN_REMOVAL), 1e-9)
    deposited = numpy.array([saturating(dose, DAYS * HAND_SOILING_YEARS) for dose in soiling]) * kept
    grime = numpy.clip((deposited + crevice) * WASHED.get(finish, 1.0), 0.0, 1.0)
    dust = numpy.clip(settled(normals, years, finish), 0.0, 1.0) * numpy.exp(-depth / DUST_RUBBED_UM)
    if not cleaned:
        dust = numpy.maximum(dust, deposition(normals, recess, depth, years, finish))
    patina = 1.0 - numpy.exp(-years * light_share(normals, light) / species(species_name).light_years)
    bearing = (points[:, 2] - floor_z < BEARING_BAND) & (normals[:, 2] < -0.7)
    return Use(wear, grime, patina, numpy.where(bearing, 0.0, knocks), depth, scuff, dust)


def dent_sites(points, knocks, years, seed):
    total = float(knocks.sum())
    if total <= 0.0:
        return []
    rng = random.Random(f"dents:{seed}")
    count = int(round(DENTS_PER_YEAR * years * min(1.0, total / (DAYS * years + 1e-9))))
    weights = (knocks / total).tolist()
    picks = rng.choices(range(len(points)), weights=weights, k=count)
    return [(index, rng.uniform(*DENT_DEPTH), rng.uniform(*DENT_RADIUS)) for index in picks]


def dented(points, normals, sites):
    moved = points.copy()
    for index, depth, radius in sites:
        distance = numpy.linalg.norm(points - points[index], axis=1)
        near = distance < radius
        fall = (1.0 - (distance[near] / radius) ** 2) ** 2
        moved[near] -= normals[index] * depth * fall[:, None]
    return moved


def finish_age(years):
    return 1.0 - math.exp(-max(years, 0.0) / FILM_YEARS)


def checks_of(years):
    return 1.0 - math.exp(-max(years, 0.0) / CHECK_YEARS)


def seasoned(points, up, shrink):
    up = numpy.asarray(up, dtype=float) / max(numpy.linalg.norm(up), 1e-12)
    height = points @ up
    base = height.min()
    return points - numpy.outer((height - base) * shrink, up)


def board_shrink(species_name, years):
    return species(species_name).radial_shrink * IN_SERVICE_SHARE * (1.0 - math.exp(-max(years, 0.0) / SHRINK_YEARS))


def dose_sources():
    return dict({kind: entry["source"] for kind, entry in CONTACTS.items()}, exposure=EXPOSURE_SOURCE, recess=RECESS_SOURCE, deposit=DEPOSIT_SOURCE, daily_use=DAILY_USE_SOURCE, light=ROOM_LIGHT_SOURCE)


def summary(values):
    return {"max": round(float(values.max()), 3) if len(values) else 0.0, "mean": round(float(values.mean()), 4) if len(values) else 0.0,
            "share_over_half": round(float((values > 0.5).mean()), 4) if len(values) else 0.0}


def unit_rows(rows):
    lengths = numpy.linalg.norm(rows, axis=1)
    return rows / numpy.maximum(lengths, 1e-12)[:, None]


def obstacles(objects):
    verts, polygons = [], []
    for obj in objects:
        offset = len(verts)
        verts.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        polygons.extend(tuple(index + offset for index in polygon.vertices) for polygon in obj.data.polygons)
    return BVHTree.FromPolygons(verts, polygons)


def refine(obj, spacing=WEAR_SPACING):
    mesh = obj.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        for _ in range(REFINE_PASSES):
            scale = obj.matrix_world.to_scale()
            longest = [edge for edge in bm.edges if edge.is_manifold and ((edge.verts[0].co - edge.verts[1].co) * max(scale)).length > spacing
                       and all(len(face.verts) == 4 and face.calc_area() > 0.0 for face in edge.link_faces)]
            if not longest:
                break
            bmesh.ops.subdivide_edges(bm, edges=longest, cuts=1, use_grid_fill=True)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
