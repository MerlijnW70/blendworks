import json
import math
import random

import numpy

from ..materials.timber_knots import KNOT_ATTRIBUTE, KNOT_SIZE_ATTRIBUTE
from ..materials.timber_live import LIVE_ATTRIBUTE
from ..materials.timber_figure import LENGTH_ATTRIBUTE
from ..materials.timber import (CHECKS_ATTRIBUTE, FINISH_AGE_ATTRIBUTE, FIBRE_ATTRIBUTE, GRAIN_ATTRIBUTE, LATHE_ATTRIBUTE, LOG_RADIUS_ATTRIBUTE, PIECE_ATTRIBUTE,
                                PLIES_ATTRIBUTE, PLY_ATTRIBUTE, TONE_ATTRIBUTE)
from ..materials.timber_species import SAPWOOD, lab_to_linear, species
from .wood_stem import ring_coordinates, sweep_offset

FRAME_PROPERTY = "wood_frame"
PIECE_VALUES = (PIECE_ATTRIBUTE, LOG_RADIUS_ATTRIBUTE, LATHE_ATTRIBUTE, PLIES_ATTRIBUTE, CHECKS_ATTRIBUTE, FINISH_AGE_ATTRIBUTE, LENGTH_ATTRIBUTE)
PIECE_SOURCE = "a part's board, log, turning and age travel on its own vertices, so a mesh joined from many parts keeps each part's figure, tone and age"
CUTS = ("riven", "flat_sawn", "quarter_sawn", "rift_sawn", "slab", "round")
LOG_RADIUS = (0.18, 0.35)
STEM_TAPER = (0.01, 0.05)
RIVEN_PITH = (0.03, 0.1)
RIVEN_SOURCE = "chair parts are riven from bolts of 25-40 cm logs split into sixths and eighths, so the pith lies a few centimetres off the part (Alexander 1978; Langsner 1997)"
TAPER_SOURCE = "hardwood logs taper about 1 cm in diameter per metre and butt logs flare to 5 cm per metre (Husch, Beers and Kershaw, Forest Mensuration, 2003); boards sawn parallel to the bark cross the rings at that slope, which draws the cathedral arches"
CHOSEN_HEART = 0.6
CHOSEN_SPREAD = 0.8
CHOSEN_SOURCE = "makers cut furniture parts from the heartwood and leave the pale sapwood at most as a sliver on a board's edge (Hoadley 2000); the part sits so its farthest corner reaches 0.6-1.4 sapwood widths in from the bark"
BOARD_SPREAD = (2.5, 0.8, 1.2)
BOARD_SPREAD_SOURCE = ("boards of one species differ by a few CIELAB units, most in lightness (standard deviations about 2-3 in L, 1 in a and b across boards, "
                       "Forests 14 (2023) 230 and 1103); drawn per board and clipped at two deviations")
CUT_SOURCES = {
    "riven": "split along the rays from a log, so the faces follow the grain and the pith lies off the part on a radius (Alexander, Make a Chair from a Tree, 1978)",
    "flat_sawn": "sawn as a tangent board through the log, pith beyond the wide face: cathedral arches on the face, arcs on the end grain (Hoadley, Understanding Wood, 2000)",
    "quarter_sawn": "sawn along a radius, rings square to the wide face: straight stripes and ray fleck (Hoadley 2000)",
    "rift_sawn": "sawn at 30-60 degrees to the rings: straight stripes, little fleck (Hoadley 2000)",
    "slab": "sawn through the log parallel to its axis, keeping the log's own round surface (live edge, with or without bark) wherever the board reaches it",
    "round": "the whole round of a log or branch, pith in the middle, bark kept or peeled",
}
LOG_CUTS = ("slab", "round")


def unit(vector):
    vector = numpy.asarray(vector, dtype=float)
    length = numpy.linalg.norm(vector)
    return vector / length if length > 1e-12 else vector


def transported_frames(path, up):
    path = numpy.asarray(path, dtype=float)
    tangents = [unit(b - a) for a, b in zip(path[:-1], path[1:])]
    normal = numpy.asarray(up, dtype=float) - numpy.dot(up, tangents[0]) * tangents[0]
    if numpy.linalg.norm(normal) < 1e-9:
        normal = numpy.cross(tangents[0], (1.0, 0.0, 0.0) if abs(tangents[0][0]) < 0.9 else (0.0, 1.0, 0.0))
    frames = []
    normal = unit(normal)
    for index, tangent in enumerate(tangents):
        if index:
            normal = unit(normal - numpy.dot(normal, tangent) * tangent)
        frames.append((tangent, unit(numpy.cross(normal, tangent)), normal))
    return frames


def pith_offset(cut, width, thickness, rng):
    if cut in LOG_CUTS:
        return (0.0, 0.0)
    log = rng.uniform(*LOG_RADIUS)
    distance = log * rng.uniform(0.35, 0.9)
    if cut == "flat_sawn":
        return (rng.uniform(-0.25, 0.25) * width, -(thickness / 2.0 + distance))
    if cut == "quarter_sawn":
        return (-(width / 2.0 + distance), rng.uniform(-0.15, 0.15) * thickness)
    if cut == "rift_sawn":
        return (-(width / 2.0 + distance) * math.cos(math.radians(45.0)), -(thickness / 2.0 + distance) * math.sin(math.radians(45.0)))
    angle = rng.uniform(0.0, math.tau)
    reach = max(width, thickness) / 2.0 + rng.uniform(*RIVEN_PITH)
    return (reach * math.cos(angle), reach * math.sin(angle))


def pith_slope(cut, rng):
    if cut in LOG_CUTS:
        return [0.0, 0.0]
    slope = rng.uniform(*STEM_TAPER) / 2.0
    if cut == "flat_sawn":
        return [rng.uniform(-0.3, 0.3) * slope, slope * rng.choice((-1.0, 1.0))]
    if cut == "quarter_sawn":
        return [slope * rng.choice((-1.0, 1.0)), rng.uniform(-0.3, 0.3) * slope]
    return [rng.uniform(-1.0, 1.0) * slope, rng.uniform(-1.0, 1.0) * slope]


def new_frame(path, up, species_name, cut, width, thickness, seed):
    if cut not in CUTS:
        raise ValueError(f"cut is one of {', '.join(CUTS)}")
    species(species_name)
    rng = random.Random(f"stock:{seed}")
    tone = [rng.gauss(0.0, 1.0) for _ in range(3)]
    return {
        "path": [list(map(float, point)) for point in path],
        "up": list(map(float, up)),
        "pith": list(pith_offset(cut, width, thickness, rng)),
        "species": species_name,
        "cut": cut,
        "pith_slope": pith_slope(cut, rng),
        "piece": rng.uniform(0.0, 1.0),
        "tone_lab": [round(max(-2.0, min(2.0, value)) * spread, 3) for value, spread in zip(tone, BOARD_SPREAD)],
        "width": width,
        "thickness": thickness,
    }


def pith_track(frame, along):
    along = numpy.asarray(along, dtype=float)
    pith = numpy.asarray(frame["pith"], dtype=float)
    slope = numpy.asarray(frame.get("pith_slope", [0.0, 0.0]), dtype=float)
    track = pith[None, :] + slope[None, :] * along[:, None]
    stem = (frame.get("log") or {}).get("stem")
    return track + sweep_offset(stem, along) if stem else track


def grain_coordinates(points, frame):
    coordinates, tangents, _, _ = grain_basis(points, frame)
    return coordinates, tangents


def grain_basis(points, frame):
    path = numpy.asarray(frame["path"], dtype=float)
    frames = transported_frames(path, frame["up"])
    starts = path[:-1]
    spans = path[1:] - starts
    lengths = numpy.linalg.norm(spans, axis=1)
    offsets = numpy.concatenate([[0.0], numpy.cumsum(lengths)[:-1]])
    relative = points[:, None, :] - starts[None, :, :]
    t = numpy.clip(numpy.einsum("nmk,mk->nm", relative, spans) / numpy.maximum(lengths * lengths, 1e-18), 0.0, 1.0)
    nearest = starts[None, :, :] + t[:, :, None] * spans[None, :, :]
    distance = numpy.linalg.norm(points[:, None, :] - nearest, axis=2)
    choice = numpy.argmin(distance, axis=1)
    rows = numpy.arange(len(points))
    along = offsets[choice] + t[rows, choice] * lengths[choice]
    side = numpy.array([frames[index][1] for index in choice])
    normal = numpy.array([frames[index][2] for index in choice])
    across = points - nearest[rows, choice]
    pith = pith_track(frame, along)
    u = numpy.einsum("nk,nk->n", across, side) - pith[:, 0]
    v = numpy.einsum("nk,nk->n", across, normal) - pith[:, 1]
    tangents = numpy.array([frames[index][0] for index in choice])
    return numpy.stack([along, u, v], axis=1), tangents, side, normal


def frame_of(obj):
    text = obj.get(FRAME_PROPERTY)
    if text is None:
        raise ValueError(f"{obj.name} is not a wood part; make it with wood_stock")
    return json.loads(text)


def log_radius(frame):
    if frame.get("log"):
        return frame["log"]["radius"]
    reach = math.hypot(*frame["pith"]) + math.hypot(frame.get("width", 0.0), frame.get("thickness", 0.0)) / 2.0
    return max(reach + SAPWOOD.get(frame["species"], 0.0) * (CHOSEN_HEART + frame["piece"] * CHOSEN_SPREAD),
               LOG_RADIUS[0] + (LOG_RADIUS[1] - LOG_RADIUS[0]) * frame["piece"])


def store_frame(obj, frame):
    obj[FRAME_PROPERTY] = json.dumps(frame)
    obj[PIECE_ATTRIBUTE] = frame["piece"]
    obj[LOG_RADIUS_ATTRIBUTE] = log_radius(frame)
    obj[LENGTH_ATTRIBUTE] = 0.0 if frame.get("closed") else float(sum(numpy.linalg.norm(numpy.subtract(b, a)) for a, b in zip(frame["path"], frame["path"][1:])))
    obj[TONE_ATTRIBUTE] = board_tone(frame)
    carry_piece(obj)


def board_tone(frame):
    if "tone_lab" not in frame:
        return frame.get("tone", [0.0, 0.0, 0.0])
    heart = species(frame["species"]).heart_lab
    shifted = tuple(base + offset for base, offset in zip(heart, frame["tone_lab"]))
    return [round(a / max(b, 1e-4) - 1.0, 4) for a, b in zip(lab_to_linear(shifted), lab_to_linear(heart))]


def write_grain(obj):
    frame = frame_of(obj)
    mesh = obj.data
    points = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    coordinates, fibres = grain_coordinates(points.reshape(-1, 3), frame)
    stem = (frame.get("log") or {}).get("stem")
    if stem:
        rings, knots, sizes, live = ring_coordinates(stem, frame["log"]["radius"], coordinates)
        vector_attribute(mesh, GRAIN_ATTRIBUTE, rings)
        vector_attribute(mesh, KNOT_ATTRIBUTE, knots)
        float_attribute(mesh, KNOT_SIZE_ATTRIBUTE, sizes)
        float_attribute(mesh, LIVE_ATTRIBUTE, live)
    else:
        vector_attribute(mesh, GRAIN_ATTRIBUTE, coordinates)
    vector_attribute(mesh, FIBRE_ATTRIBUTE, fibres)
    if frame.get("plies"):
        slope = frame.get("pith_slope", [0.0, 0.0])
        across = coordinates[:, 2] + frame["pith"][1] + slope[1] * coordinates[:, 0]
        thickness = frame["section"].get("thickness", frame["thickness"])
        float_attribute(mesh, PLY_ATTRIBUTE, (across / thickness + 0.5) * frame["plies"])
        obj[PLIES_ATTRIBUTE] = float(frame["plies"])
    carry_piece(obj)
    return coordinates


def carry_piece(obj):
    mesh = obj.data
    count = len(mesh.vertices)
    for name in PIECE_VALUES:
        float_attribute(mesh, name, numpy.full(count, float(obj.get(name, 0.0))))
    vector_attribute(mesh, TONE_ATTRIBUTE, numpy.tile(numpy.asarray(list(obj.get(TONE_ATTRIBUTE, (0.0, 0.0, 0.0))), dtype=float), (count, 1)))


def float_attribute(mesh, name, values):
    attribute = mesh.attributes.get(name) or mesh.attributes.new(name, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def vector_attribute(mesh, name, values):
    attribute = mesh.attributes.get(name)
    if attribute is not None and (attribute.domain != "POINT" or attribute.data_type != "FLOAT_VECTOR"):
        mesh.attributes.remove(attribute)
        attribute = None
    attribute = attribute or mesh.attributes.new(name, "FLOAT_VECTOR", "POINT")
    attribute.data.foreach_set("vector", numpy.asarray(values, dtype=numpy.float32).ravel())


def grain_report(obj):
    frame = frame_of(obj)
    path = numpy.asarray(frame["path"], dtype=float)
    direction = unit(path[-1] - path[0])
    return {"species": frame["species"], "cut": frame["cut"], "along": [round(float(value), 4) for value in direction],
            "pith_offset": [round(value, 4) for value in frame["pith"]], "path_points": len(path), "cut_source": CUT_SOURCES[frame["cut"]]}


def respecies(obj, frame, species_name):
    species(species_name)
    frame = dict(frame, species=species_name)
    store_frame(obj, frame)
    return frame
