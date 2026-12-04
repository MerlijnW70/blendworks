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
    "body": {"abrasion": 1.0, "soiling": 0.4, "knocks": 0.0, "grit": 0.15, "source": "clothing slides on the seat front and arm tops: the finish wears through first there"},
    "heel": {"abrasion": 1.0, "soiling": 0.6, "knocks": 1.0, "grit": 1.0, "source": "shoe heels rest and scrape on the front stretchers: grit wears and dents them"},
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
WEAR_SPACING_SOURCE = "hands, seats and heels touch patches 5-20 cm across, so the surface that carries the doses is sampled at 40 mm or finer before they are written; finer sampling would multiply a chair's triangles; edges between quads are split into a grid, and long edges between triangles (a tessellated CAD part) are bisected longest first with each triangle cut to its opposite corner, so the surface stays closed and stays triangles"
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
        abrasion += events * kind["abrasion"]
        soiling += events * kind["soiling"]
        knocks += events * kind["knocks"]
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
    return light.get("share", 0.3) * (0.4 * sky + 0.6 * sun)


def aged(points, normals, contacts, light, years, floor_z, species_name, finish, rings, tree=None, tolerance=1.0):
    abrasion, soiling, knocks, grit = contact_doses(points, normals, contacts, years, floor_z, tree)
    sensitivity = REFERENCE_HARDNESS / species(species_name).hardness * FINISH_WEAR.get(finish, 1.0)
    wear = numpy.array([saturating(dose * sensitivity, DAYS * LACQUER_WEAR_YEARS * tolerance) for dose in abrasion])
    depth = abrasion * sensitivity / (DAYS * LACQUER_WEAR_YEARS * tolerance) * ABRASION_REFERENCE_UM
    scuff = grit / numpy.maximum(abrasion, 1e-9)
    crevice = crevice_share(points, rings) * CREVICE_SOILING * min(years / HAND_SOILING_YEARS, 1.0)
    kept = soiling / numpy.maximum(soiling + abrasion * GRIME_REMOVAL * (1.0 if finish in SEALED else OPEN_REMOVAL), 1e-9)
    deposited = numpy.array([saturating(dose, DAYS * HAND_SOILING_YEARS) for dose in soiling]) * kept
    grime = numpy.clip((deposited + crevice) * WASHED.get(finish, 1.0), 0.0, 1.0)
    dust = numpy.clip(settled(normals, years, finish), 0.0, 1.0) * numpy.exp(-depth / DUST_RUBBED_UM)
    patina = 1.0 - numpy.exp(-years * light_share(normals, light) / species(species_name).light_years)
    return Use(wear, grime, patina, knocks, depth, scuff, dust)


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


def long_edges(bm, spacing, scale, corners):
    return [edge for edge in bm.edges if edge.is_manifold and (edge.verts[0].co - edge.verts[1].co).length * scale > spacing
            and all(len(face.verts) == corners and face.calc_area() > 0.0 for face in edge.link_faces)]


def bisect_edge(edge):
    _, middle = bmesh.utils.edge_split(edge, edge.verts[0], 0.5)
    for face in list(middle.link_faces):
        loop = next(item for item in face.loops if item.vert == middle)
        bmesh.utils.face_split(face, middle, loop.link_loop_next.link_loop_next.vert)


def bisect_triangles(bm, spacing, scale):
    for edge in sorted(long_edges(bm, spacing, scale, 3), key=lambda item: -item.calc_length()):
        if edge.is_valid and all(len(face.verts) == 3 for face in edge.link_faces):
            bisect_edge(edge)


def refine(obj, spacing=WEAR_SPACING):
    mesh = obj.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        scale = max(obj.matrix_world.to_scale())
        for _ in range(REFINE_PASSES):
            quads = long_edges(bm, spacing, scale, 4)
            triangles = long_edges(bm, spacing, scale, 3)
            if not quads and not triangles:
                break
            if quads:
                bmesh.ops.subdivide_edges(bm, edges=quads, cuts=1, use_grid_fill=True)
            bisect_triangles(bm, spacing, scale)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
