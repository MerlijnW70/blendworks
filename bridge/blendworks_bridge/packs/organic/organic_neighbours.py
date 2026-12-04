from dataclasses import dataclass

import numpy

from ...core import kernel_loader
from .organic_records import Grid

FAR = 1.0
SEED_STEPS = 2.0


@dataclass
class Neighbour:
    name: str
    vertices: numpy.ndarray
    triangles: numpy.ndarray

    def bounds(self):
        return self.vertices.min(axis=0), self.vertices.max(axis=0)


def sub_grid(grid, span):
    origin = tuple(grid.origin[axis] + grid.step * span[axis][0] for axis in range(3))
    return Grid(origin, grid.step, tuple(span[axis][1] - span[axis][0] for axis in range(3)))


def region(span):
    return tuple(slice(span[axis][0], span[axis][1]) for axis in (2, 1, 0))


def neighbour_distance(engine, grid, neighbour, clearance):
    low, high = neighbour.bounds()
    pad = clearance + SEED_STEPS * grid.step
    span = grid.span(low - pad, high + pad)
    if span is None or any(last - first < 2 for first, last in span):
        return None, None
    try:
        return span, engine.envelope_field(sub_grid(grid, span), neighbour.vertices, neighbour.triangles)
    except kernel_loader.NativeError:
        return None, None


def room_field(engine, grid, neighbours, clearance):
    if not neighbours:
        return None, None, []
    room = numpy.full(grid.shape, FAR)
    nearest = numpy.zeros(grid.shape)
    reached = []
    for index, neighbour in enumerate(neighbours):
        span, distance = neighbour_distance(engine, grid, neighbour, clearance)
        if span is None:
            continue
        reached.append(neighbour.name)
        window, owners = room[region(span)], nearest[region(span)]
        closer = distance - clearance < window
        window[closer] = (distance - clearance)[closer]
        owners[closer] = index
    return room, nearest, reached


def clip_reports(row, step, neighbours, width):
    clipped = []
    for index, neighbour in enumerate(neighbours):
        voxels, beyond = row[width + 2 * index], row[width + 2 * index + 1]
        if voxels > 0:
            clipped.append({"by": "neighbour", "part": neighbour.name, "voxels": int(voxels), "beyond_mm": round(float(beyond) * 1000.0, 3), "voxel_mm": round(step * 1000.0, 4),
                            "meaning": "the change grew within the clearance of this neighbouring part; it was cut back to the clearance there"})
    return clipped


def neighbour_totals(rows, neighbours, clearance):
    totals = []
    for neighbour in neighbours:
        found = [entry for row in rows for entry in row["clipped"] if entry["by"] == "neighbour" and entry["part"] == neighbour.name]
        totals.append({"part": neighbour.name, "clipped_voxels": sum(entry["voxels"] for entry in found), "beyond_mm": max([entry["beyond_mm"] for entry in found], default=0.0),
                       "operations": sorted({row["index"] for row in rows for entry in row["clipped"] if entry["by"] == "neighbour" and entry["part"] == neighbour.name})})
    return {"clearance_mm": round(clearance * 1000.0, 4), "parts": totals}
