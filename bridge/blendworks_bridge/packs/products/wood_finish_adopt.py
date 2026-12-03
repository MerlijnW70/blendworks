import zlib

import numpy

from ...core.errors import bad_args
from .wood_grain import FRAME_PROPERTY, LOG_CUTS, CUTS, new_frame, store_frame, write_grain

ADOPT_CUTS = tuple(cut for cut in CUTS if cut not in LOG_CUTS)
ADOPTED_SECTION = "mesh"
GRAIN_SOURCE = ("a part not made by wood_stock gets a straight grain line through its middle: along the given grain direction, else along the longest "
                "axis of its vertices (the main direction of the part); the thinnest axis across it is the board's thickness, and the pith lies where the "
                "cut puts it, as for a blank")


def is_wood(obj):
    return obj.get(FRAME_PROPERTY) is not None


def local_points(obj):
    points = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", points)
    return points.reshape(-1, 3)


def unit(vector):
    vector = numpy.asarray(vector, dtype=float)
    return vector / max(numpy.linalg.norm(vector), 1e-12)


def principal_axes(points):
    centred = points - points.mean(axis=0)
    values, vectors = numpy.linalg.eigh(centred.T @ centred)
    return vectors[:, numpy.argsort(values)[::-1]].T


def grain_axes(obj, points, grain):
    axes = principal_axes(points)
    if grain is None:
        along = axes[0]
    else:
        along = unit(numpy.array(obj.matrix_world.to_3x3().inverted()) @ numpy.asarray(grain, dtype=float))
    across = [axis - (axis @ along) * along for axis in axes if abs(axis @ along) < 0.999]
    thin = unit(min(across, key=lambda axis: numpy.ptp(points @ unit(axis))))
    return along, thin


def adopted_frame(obj, species_name, cut, grain):
    points = local_points(obj)
    if len(points) < 4:
        raise bad_args(f"{obj.name} has too few vertices to carry a wood grain")
    along, up = grain_axes(obj, points, grain)
    side = unit(numpy.cross(up, along))
    spans = [points @ axis for axis in (along, side, up)]
    length, width, thickness = (float(numpy.ptp(span)) for span in spans)
    if min(length, width, thickness) <= 0.0:
        raise bad_args(f"{obj.name} is flat; wood needs a thickness")
    centre = sum(((span.max() + span.min()) / 2.0) * axis for span, axis in zip(spans, (along, side, up)))
    path = [centre - along * length / 2.0, centre + along * length / 2.0]
    frame = new_frame(path, up, species_name, cut, width, thickness, zlib.crc32(obj.name.encode("utf-8")))
    frame["section"] = {"kind": ADOPTED_SECTION, "width": width, "thickness": thickness}
    return frame


def adopt(obj, species_name, cut, grain):
    if obj.type != "MESH":
        raise bad_args(f"{obj.name} is not a mesh")
    if species_name is None:
        raise bad_args(f"{obj.name} is not a wood part; give species to put a wood look on it")
    frame = adopted_frame(obj, species_name, cut, grain)
    store_frame(obj, frame)
    write_grain(obj)
    return frame
