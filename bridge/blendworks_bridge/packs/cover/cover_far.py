"""Ground cover from afar: the share of the cover the instances leave to the ground at each vertex, and the one colour
the cover has where it is not drawn. With full cover share c and a drawn share d, the instances hide c * d of the
ground; the ground then takes the cover's far colour by c (1 - d) / (1 - c d), so instances and ground together show
the cover share c at every distance and on every surface the ground material reaches, drawn or not."""

import numpy

from .cover_contact import triangle_coverage, vertex_values
from .cover_far_colour import class_appearance
from .cover_lod import LEAST_SINE, drawn_share, view_direction, view_sines
from .cover_masks import view_mask
from ...core.ground import band as water_band
from ...core.mesh_points import write_point_attribute

NEAR_ATTRIBUTE = "cover_near"
LEAST_DRAWN_WEIGHT = 1e-6
WHOLE = 0.999


def population_weights(placed_list):
    """Each population's share of the full cover: the ground its elements hide at full density."""
    totals = numpy.array([float(placed.footprint.sum()) if len(placed) else 0.0 for placed in placed_list])
    if totals.sum() <= 0.0:
        return numpy.full(len(placed_list), 1.0 / max(len(placed_list), 1))
    return totals / totals.sum()


def far_look(populations, weights):
    looks = [class_appearance(population) for population in populations]
    colour = numpy.sum([weight * numpy.array(look[0]) for weight, look in zip(weights, looks)], axis=0)
    roughness = float(sum(weight * look[1] for weight, look in zip(weights, looks)))
    return tuple(float(value) for value in colour), roughness


def vertex_points(target):
    mesh = target.data
    local = numpy.empty(len(mesh.vertices) * 3, dtype=numpy.float64)
    mesh.vertices.foreach_get("co", local)
    matrix = numpy.array(target.matrix_world)
    return local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def vertex_edges(surface, edges, count, factor):
    values = numpy.ones(count)
    if edges is not None:
        values[surface.vertex_ids.ravel()] = edges.at_corners(surface, factor).ravel()
    return values


def vertex_drawn(populations, weights, points, view, factors, edges, context):
    """Share of the full cover the instances draw at each vertex: the populations' drawn shares by their weights."""
    distances = view.distances(points)
    seen = edges
    if context["view_only"] and context["cameras"]:
        seen = seen * numpy.max([view_mask(points, camera, context["scene"], context["view_margin"]) for camera in context["cameras"]], axis=0)
    return seen * numpy.sum([weight * drawn_share(population, view.falloff(distances, factor)) for population, weight, factor in zip(populations, weights, factors)], axis=0)


def seen_cover(top, sines):
    """The share of ground a cover hides seen at elevation sine, from the share it hides seen from above: by the canopy
    gap fraction exp(-k / sine) (Beer-Lambert, Nilson 1971), a slant view sees 1 - (1 - top) ** (1 / sine)."""
    return 1.0 - numpy.power(numpy.clip(1.0 - top, 0.0, 1.0), 1.0 / numpy.maximum(sines, LEAST_SINE))


def vertex_habitat(populations, weights, surface, liquid, count):
    if liquid is None:
        return numpy.ones(count)
    depth = numpy.zeros(count)
    depth[surface.vertex_ids.ravel()] = numpy.asarray(liquid).ravel()
    return numpy.sum([weight * water_band(-depth, population["liquid"], population["shore"]) for population, weight in zip(populations, weights)], axis=0)


def far_shares(full, drawn, areas, whole, sines, far_sine, habitat=1.0):
    """(far share, ground share of the far colour per vertex). The full cover seen from above is averaged over the
    vertices drawn wholly (outside the edge fade, weighted by the drawn share, where the measured cover is the full one);
    vertices drawn thinly lean on that mean. Seen at each vertex's own elevation, the ground takes the far colour by
    c (1 - d) / (1 - c d); a surface without the attribute takes the far share, the cover seen at far_sine."""
    weight = drawn * areas * whole
    mean = float((full * weight).sum() / weight.sum()) if weight.sum() > LEAST_DRAWN_WEIGHT else float(full.mean())
    cover = seen_cover(drawn * full + (1.0 - drawn) * mean * habitat, sines)
    ground = cover * (1.0 - drawn) / numpy.maximum(1.0 - cover * drawn, 1e-9)
    return float(seen_cover(numpy.array([mean]), numpy.array([far_sine]))[0]), numpy.clip(ground, 0.0, 1.0)


def write_far(target, surface, populations, placed_list, view, factors, edges, context):
    """Write NEAR_ATTRIBUTE on the target; returns the far look (colour, roughness and the far share), the direction
    towards the camera where the cover thins out (None without a camera or point) and the drawn share per vertex. The
    attribute is 1 - ground share / far share, so a surface without it (0) takes the far share of the far colour."""
    count = len(target.data.vertices)
    weights = population_weights(placed_list)
    colour, roughness = far_look(populations, weights)
    full = vertex_values(surface, triangle_coverage(surface, placed_list), count)
    areas = numpy.zeros(count)
    for corner in range(3):
        numpy.add.at(areas, surface.vertex_ids[:, corner], surface.areas / 3.0)
    points = vertex_points(target)
    edge = numpy.sum([weight * vertex_edges(surface, edges, count, factor) for weight, factor in zip(weights, factors)], axis=0)
    drawn = vertex_drawn(populations, weights, points, view, factors, edge, context)
    direction = view_direction(view.origin, points, drawn) if view.origin is not None else None
    far_sine = float(direction[2]) if direction is not None else 1.0
    habitat = vertex_habitat(populations, weights, surface, context.get("liquid"), count)
    share, ground = far_shares(full, drawn, areas, edge >= WHOLE, view_sines(view, points), far_sine, habitat)
    near = 1.0 - ground / share if share > 0.0 else numpy.ones(count)
    write_point_attribute(target.data, NEAR_ATTRIBUTE, near)
    target.data.update()
    look = {"colour": colour, "roughness": roughness, "share": share, "weights": [round(float(w), 4) for w in weights],
            "drawn_mean": round(float((drawn * areas).sum() / max(areas.sum(), 1e-12)), 4),
            "ground_share": [round(float(ground.min()), 4), round(float(ground.max()), 4)]}
    return look, direction
