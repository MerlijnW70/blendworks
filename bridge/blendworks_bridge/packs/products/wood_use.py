import math
import random

import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ..materials.use_dose import HAND_SOILING_YEARS, LACQUER_WEAR_YEARS, saturating
from ..materials.timber_species import species
from .wood_joinery import ring_distance

DAYS = 365.0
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
    "hand": {"abrasion": 0.3, "soiling": 1.0, "knocks": 0.0, "source": "hands leave sebum and dirt and rub lightly: handled rails darken and polish (Hon and Minemura 2001; interior_age hand soiling)"},
    "body": {"abrasion": 1.0, "soiling": 0.15, "knocks": 0.0, "source": "clothing slides on the seat front and arm tops: the finish wears through first there"},
    "heel": {"abrasion": 1.0, "soiling": 0.6, "knocks": 1.0, "source": "shoe heels rest and scrape on the front stretchers: grit wears and dents them"},
    "floor": {"abrasion": 1.2, "soiling": 0.8, "knocks": 0.6, "source": "feet drag on the floor and bump furniture"},
}
FINISH_WEAR = {"raw": 1.4, "oil": 1.0, "varnish": 0.7, "lacquer": 0.8}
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


def contact_doses(points, normals, contacts, years, floor_z, tree=None):
    abrasion = numpy.zeros(len(points))
    soiling = numpy.zeros(len(points))
    knocks = numpy.zeros(len(points))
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
        abrasion += events * kind["abrasion"]
        soiling += events * kind["soiling"]
        knocks += events * kind["knocks"]
    return abrasion, soiling, knocks


def crevice_share(points, rings):
    mouths, radii = rings
    if not mouths:
        return numpy.zeros(len(points))
    return kernel(ring_distance(points, mouths, radii), CREVICE)


def light_share(normals, light):
    direction = numpy.asarray(light.get("direction", (0.0, 0.0, 1.0)), dtype=float)
    direction = direction / max(numpy.linalg.norm(direction), 1e-9)
    sky = 0.5 + 0.5 * normals[:, 2]
    sun = numpy.maximum(normals @ direction, 0.0)
    return light.get("share", 0.3) * (0.4 * sky + 0.6 * sun)


def aged(points, normals, contacts, light, years, floor_z, species_name, finish, rings, tree=None, tolerance=1.0):
    abrasion, soiling, knocks = contact_doses(points, normals, contacts, years, floor_z, tree)
    sensitivity = REFERENCE_HARDNESS / species(species_name).hardness * FINISH_WEAR.get(finish, 1.0)
    wear = numpy.array([saturating(dose * sensitivity, DAYS * LACQUER_WEAR_YEARS * tolerance) for dose in abrasion])
    crevice = crevice_share(points, rings) * CREVICE_SOILING * min(years / HAND_SOILING_YEARS, 1.0)
    grime = numpy.clip(numpy.array([saturating(dose, DAYS * HAND_SOILING_YEARS) for dose in soiling]) + crevice, 0.0, 1.0)
    patina = 1.0 - numpy.exp(-years * light_share(normals, light) / species(species_name).light_years)
    return wear, grime, patina, knocks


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
    return {kind: entry["source"] for kind, entry in CONTACTS.items()}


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
