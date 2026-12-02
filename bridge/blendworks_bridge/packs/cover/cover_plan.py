"""Ground cover planning: drawing candidates, budgets and populations of placed instances."""

import math

import numpy
from mathutils import Vector

from ...core import world as world_state
from .cover_patches import clone_variants
from .cover_season import straw_share
from .cover_water import WATER_INPUTS
from .cover_kinds import BLADE_KINDS
from .cover_wind import lean_in_wind
from .cover_allocation import factors_for, screen_weight, seen_area, solve_factor
from .cover_lod import density_for_cover, drawn_share
from .cover_masks import expensive_masks, obstacle_set, population_masks, view_mask
from .cover_pieces import restrict_to_views
from .cover_sampling import clumped_candidates, expected_count, pieces_of, surface_triangles, uniform_candidates
from .meadow_rules import has_effect, instance_shares, ladder_pick, uses_fields
from ..modelling.scatter_frames import instance_rotations

VIEW_SLACK = 2.0
CANDIDATE_FLOOR = 200_000
CANDIDATE_CEILING = 8_000_000
SMALLEST_COSINE = 0.2
BEND_CHECK = 0.0005
RIM_CHUNK = 20_000
STONE_LEAN = 35.0


class Draw:
    def __init__(self, candidates, uniforms, distances, masks, drawn):
        self.candidates = candidates
        self.uniforms = uniforms
        self.distances = distances
        self.masks = masks
        self.drawn = drawn

    def accepted(self, view, factor):
        return self.uniforms * self.candidates.bound < view.falloff(self.distances, factor) * self.masks


def candidate_limit(budget):
    return min(CANDIDATE_CEILING, max(3 * budget, CANDIDATE_FLOOR))


def drawing_factors(surface, populations, view, limit, shares, weights):
    counts = [lambda factor, population=population, share=share: expected_count(surface, view, factor, population["density"], share=share)
              for population, share in zip(populations, shares)]
    common = solve_factor(lambda factor: sum(count(factor) for count in counts), limit, 1.0)
    own, _ = factors_for(counts, weights, limit, [1.0] * len(populations))
    return [max(common, factor) for factor in own]


def density_share(population, context):
    """Per triangle, an upper bound of the population's field density response, so candidates are drawn where it can
    grow; None for clumped populations, whose children land beyond their parent's triangle."""
    if context.get("fields") is None or "clumping" in population or not uses_fields(population):
        return None
    return context["fields"].triangle_bound(population)


def draw_population(surface, tree, population, index, view, factor, seed, context, share, footprint):
    rng = numpy.random.default_rng([seed, index, 0x6C0E7])
    if "clumping" in population:
        candidates = clumped_candidates(surface, tree, rng, population["density"], population["clumping"], view, factor)
    else:
        candidates = uniform_candidates(surface, rng, population["density"], view, factor, share)
    drawn = len(candidates)
    uniforms = rng.uniform(size=drawn)
    distances = view.distances(candidates.points)
    open_now = uniforms * candidates.bound < view.falloff(distances, factor)
    keep = numpy.nonzero(open_now)[0]
    candidates, uniforms, distances = candidates.subset(keep), uniforms[keep], distances[keep]
    masks = population_masks(surface, population, candidates, context)
    if context["view_only"]:
        masks *= numpy.max([view_mask(candidates.points, camera, context["scene"], context["view_margin"]) for camera in context["cameras"]], axis=0)
    if context.get("edges") is not None and context["edges"].active:
        overlap = population["density"] * footprint * drawn_share(population, view.falloff(distances, factor)) / context["edges"].sines(candidates.points)
        masks *= density_for_cover(context["edges"].at(candidates.points, candidates.triangle, candidates.weights, factor), overlap)
    masks = numpy.where(uniforms * candidates.bound < view.falloff(distances, factor) * masks, masks, 0.0)
    masks = expensive_masks(population, candidates.points, context, masks)
    keep = numpy.nonzero(masks > 0.0)[0]
    return Draw(candidates.subset(keep), uniforms[keep], distances[keep], masks[keep], drawn)


def budget_factors(draws, view, starts, budget, weights, sward):
    counts = [lambda factor, draw=draw: int(draw.accepted(view, factor).sum()) for draw in draws]
    return factors_for(counts, weights, budget, starts, sward)


def sward_of(populations, elements):
    seen = [seen_area(population, elements[population["name"]]) for population in populations]
    cover = [population["density"] * area for population, area in zip(populations, seen)]
    lead = int(numpy.argmax(cover))
    return lead, {index for index, area in enumerate(seen) if area <= seen[lead] and index != lead}


class Placed:
    def __init__(self, positions, matrices, pick, card, tint, key, footprint, triangle, distances, cards, straw=None, water=None):
        self.positions = positions
        self.matrices = matrices
        self.pick = pick
        self.card = card
        self.tint = tint
        self.key = key
        self.footprint = footprint
        self.triangle = triangle
        self.distances = distances
        self.cards = cards
        self.straw = numpy.zeros(len(positions)) if straw is None else straw
        self.water = water

    def __len__(self):
        return len(self.positions)


def rim_lift(triangles, points, rotations, stretch, bases):
    lifts = numpy.zeros(len(points))
    for start in range(0, len(points), RIM_CHUNK):
        part = slice(start, start + RIM_CHUNK)
        lifts[part] = rim_lift_chunk(triangles, points[part], rotations[part], stretch[part], bases[part])
    return lifts


def rim_lift_chunk(triangles, points, rotations, stretch, bases):
    count = len(points)
    offsets = numpy.einsum("nkj,nij->nki", bases * stretch[:, None, :], rotations)
    reach = 2.0 * numpy.linalg.norm(offsets, axis=2).max(axis=1) + 0.05
    axes = rotations[:, :, 2]
    rims = points[:, None, :] + offsets
    origins = (rims + (axes * reach[:, None])[:, None, :]).reshape(-1, 3)
    downs = numpy.repeat(-axes, offsets.shape[1], axis=0)
    lengths = numpy.repeat(2.0 * reach, offsets.shape[1])
    hits = triangles.rays(origins, downs, lengths)
    gaps = numpy.einsum("nki,ni->nk", rims - hits.reshape(count, -1, 3), axes)
    return numpy.maximum(numpy.nan_to_num(gaps, nan=0.0).max(axis=1), 0.0)


def surface_creases(surface):
    cached = getattr(surface, "creases", None)
    if cached is not None:
        return cached
    count = len(surface.areas)
    edges = numpy.concatenate([numpy.sort(surface.vertex_ids[:, [first, second]], axis=1) for first, second in ((0, 1), (1, 2), (2, 0))])
    owners = numpy.tile(numpy.arange(count), 3)
    order = numpy.lexsort((edges[:, 1], edges[:, 0]))
    edges, owners = edges[order], owners[order]
    shared = numpy.nonzero(numpy.all(edges[1:] == edges[:-1], axis=1))[0]
    first, second = owners[shared], owners[shared + 1]
    turn = numpy.arccos(numpy.clip(numpy.einsum("ij,ij->i", surface.normals[first], surface.normals[second]), -1.0, 1.0))
    creases = numpy.zeros(count)
    numpy.maximum.at(creases, first, turn)
    numpy.maximum.at(creases, second, turn)
    widened = creases.copy()
    numpy.maximum.at(widened, first, creases[second])
    numpy.maximum.at(widened, second, creases[first])
    surface.creases = widened
    return widened


def chosen_forms(population, distances, view):
    if population["form"] == "geometry":
        return numpy.zeros(len(distances), dtype=bool)
    if population["form"] == "cards":
        return numpy.ones(len(distances), dtype=bool)
    if view.origin is None:
        return numpy.zeros(len(distances), dtype=bool)
    return distances > population["card_distance"]


def field_shares(population, candidates, context, rng):
    count = len(candidates)
    if context.get("fields") is None or not uses_fields(population) or count == 0:
        return numpy.ones(count), numpy.zeros(count), None, None
    values = context["fields"].at(candidates)
    height, dryness, maturity = instance_shares(population, values, rng)
    water = None if "drought" not in values else dict({name: values[name] for name in WATER_INPUTS}, rest=dryness - values["drought"])
    return height, straw_share(dryness, population), maturity if has_effect(population, "maturity") else None, water


def lean_on_stones(rotations, points, population, context):
    """Blades that grow against a stone lean on it: within one blade height of the stone the blade tilts towards the stone
    by up to STONE_LEAN degrees, the more the closer it grows, so the grass hides the stone's foot. The tilt turns the
    clump about its root once it is set into the ground, so the root stays where it grows."""
    stones = obstacle_set({"objects": context["stones"]}, context["depsgraph"], context["obstacles"])
    reach = float(population["params"]["height"][1])
    up = numpy.array([0.0, 0.0, 1.0])
    gaps, _ = stones.box_gaps(points)
    for row in numpy.nonzero(gaps <= reach)[0].tolist():
        location, _, _, gap = stones.tree.find_nearest(Vector(points[row]), reach)
        if location is None:
            continue
        toward = numpy.array([location.x - points[row][0], location.y - points[row][1], 0.0])
        length = float(numpy.linalg.norm(toward))
        if length < 1e-6:
            continue
        axis = numpy.cross(up, toward / length)
        angle = math.radians(STONE_LEAN) * (1.0 - min(gap / reach, 1.0))
        rotations[row] = rotation_about(axis, angle) @ rotations[row]
    return rotations


def rotation_about(axis, angle):
    x, y, z = axis
    c, s, t = math.cos(angle), math.sin(angle), 1.0 - math.cos(angle)
    return numpy.array([[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
                        [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
                        [t * x * z - s * y, t * y * z + s * x, t * z * z + c]])


def place_population(surface, draw, population, index, view, factor, seed, elements, context):
    rng = numpy.random.default_rng([seed, index, 0x91ACE])
    accepted = numpy.nonzero(draw.accepted(view, factor))[0]
    candidates = draw.candidates.subset(accepted)
    distances = draw.distances[accepted]
    falloff = numpy.maximum(view.falloff(distances, factor), 1e-6)
    count = len(accepted)
    faces = surface.normals[candidates.triangle]
    rotations = instance_rotations(faces, {"align": "blend", "align_factor": population["align"], "tilt": population["tilt"], "random_yaw": True}, rng)
    low, high = population["scale_range"]
    scales = rng.uniform(low, high, count)
    widen = numpy.minimum(population["max_widen"], falloff ** -0.5) if population["widen"] else numpy.ones(count)
    variants = elements.variants
    variant = rng.integers(0, variants, count)
    if population["params"].get("species"):
        variant = clone_variants(candidates.points, variants, seed + population.get("patch_index", index), rng)
    height, straw, maturity, water = field_shares(population, candidates, context, numpy.random.default_rng([seed, index, 0xF1E1D]))
    if maturity is not None:
        variant = ladder_pick(maturity, variants)
    cards = chosen_forms(population, distances, view)
    card_index = variant + (variants if elements.has_both else 0)
    pick = numpy.where(cards & elements.has_both, card_index, variant)
    radius = elements.base_radius[pick] * scales * widen
    axes = rotations[:, :, 2]
    cosine = numpy.clip(numpy.einsum("ij,ij->i", axes, faces), SMALLEST_COSINE, 1.0)
    sine = numpy.sqrt(1.0 - cosine * cosine)
    embed = population["embed"] * scales * elements.embedded[pick]
    sink = (embed + radius * sine) / cosine
    bend = surface_creases(surface)[candidates.triangle] * radius
    curved = numpy.nonzero(bend > BEND_CHECK)[0]
    if len(curved):
        stretch = numpy.stack([scales * widen, scales * widen, scales], axis=1)[curved]
        lift = rim_lift(surface_triangles(surface), candidates.points[curved], rotations[curved], stretch, elements.padded_bases[pick[curved]])
        sink[curved] = embed[curved] + lift
    positions = candidates.points - axes * sink[:, None]
    matrices = numpy.zeros((count, 4, 4), dtype=numpy.float32)
    if context.get("stones") and population["element"] in BLADE_KINDS:
        rotations = lean_on_stones(rotations.copy(), candidates.points, population, context)
    gusts = gusts_over(context["scene"]) if context.get("scene") is not None and population["element"] in BLADE_KINDS else None
    if gusts is not None:
        rotations, _ = lean_in_wind(rotations, candidates.points, gusts, rotation_about)
    matrices[:, :3, :3] = rotations * numpy.stack([scales * widen, scales * widen, scales * height], axis=1)[:, None, :]
    matrices[:, :3, 3] = positions
    matrices[:, 3, 3] = 1.0
    tint = rng.uniform(-1.0, 1.0, count) * population["color_variation"]
    key = (rng.permutation(count) + rng.uniform(size=count)) / max(count, 1)
    footprint = elements.footprint[pick] * scales**2 / falloff
    return Placed(positions, matrices, pick.astype(numpy.int32), card_index.astype(numpy.int32), tint, key, footprint, candidates.triangle, distances, cards, straw, water)


def population_report(population, draw, placed, view, factor, surface_area):
    report = {
        "name": population["name"],
        "element": population["element"],
        "count": len(placed),
        "density": population["density"],
        "candidates": int(draw.drawn),
        "mean_density": round(len(placed) / surface_area, 6) if surface_area > 0 else 0.0,
        "card_share": round(float(placed.cards.mean()), 6) if len(placed) else 0.0,
    }
    if view.origin is not None:
        report["near"] = round(factor * view.near, 6)
        report["farthest"] = round(float(placed.distances.max()), 6) if len(placed) else 0.0
    if "season" in population:
        report["season"] = population["season"]
    return report


def mean_footprint(population, elements):
    """Mean ground area one element hides: its footprint times the mean square of its scale."""
    low, high = population["scale_range"]
    return float(numpy.mean(elements.footprint)) * (low * low + low * high + high * high) / 3.0


def plan_cover(surface, tree, populations, view, budget, seed, context, elements):
    if context["view_only"] and context["cameras"] and view.origin is not None:
        restrict_to_views(pieces_of(surface, view), surface, context["cameras"], context["scene"], context["view_margin"], VIEW_SLACK)
    shares = [density_share(population, context) for population in populations]
    weights = None if view.origin is None else [screen_weight(population, elements[population["name"]]) for population in populations]
    footprints = [mean_footprint(population, elements[population["name"]]) for population in populations]

    def drawn(limit, before=None):
        starts = drawing_factors(surface, populations, view, limit, shares, weights)
        if before is not None:
            starts = [max(start, old) for start, old in zip(starts, before[0])]
        draws = [before[1][index] if before is not None and start <= before[0][index] else
                 draw_population(surface, tree, population, index, view, start, seed, context, share, footprint)
                 for index, (population, share, footprint, start) in enumerate(zip(populations, shares, footprints, starts))]
        return starts, draws

    limit = candidate_limit(budget)
    starts, draws = drawn(limit)
    accepted = sum(int(draw.accepted(view, start).sum()) for draw, start in zip(draws, starts))
    if 0 < accepted < budget and min(starts) < 1.0 and limit < CANDIDATE_CEILING:
        starts, draws = drawn(min(CANDIDATE_CEILING, int(limit * budget / accepted)), (starts, draws))
    factors, _ = budget_factors(draws, view, starts, budget, weights, None if weights is None else sward_of(populations, elements))
    placed = [place_population(surface, draw, population, index, view, factor, seed, elements[population["name"]], context)
              for index, (draw, population, factor) in enumerate(zip(draws, populations, factors))]
    reports = [population_report(population, draw, item, view, factor, surface.area) for population, draw, item, factor in zip(populations, draws, placed, factors)]
    return placed, reports, factors, starts


def gusts_over(scene):
    found = world_state.PROVIDERS.get("gusts")
    return None if found is None else found(scene)
