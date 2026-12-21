from collections import deque

import numpy

from ...core import mesh_points
from ...core.ground import sample as ground_sample
from ..terrain.grain_scale import FINEST_GRAIN, SEDIMENT_CLASSES, grain_field, grain_of_field
from .cover_kernels import nearest_distances

CURRENT_SPAN = 1.0
STREAM_DEPTH_SPAN = 1.0
WATER_REACH_SPAN = 20.0
FORMED_RELIEF = "ground_relief_formed"
SEDIMENT_BAND = (0.3, 0.7)


def smoothstep(low, high, values):
    t = numpy.clip((values - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def offshore_distance(grid, wet):
    result = numpy.zeros(grid.shape)
    if not wet.any() or wet.all():
        return result
    padded = numpy.pad(wet, 1, mode="edge")
    neighbour_dry = ~(padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:])
    xs, ys = grid.centres()
    dry = ~wet
    shore = numpy.column_stack([xs[dry & neighbour_dry], ys[dry & neighbour_dry]]) if (dry & neighbour_dry).any() else numpy.column_stack([xs[dry], ys[dry]])
    rows, columns = numpy.nonzero(wet)
    result[rows, columns] = nearest_distances(shore, numpy.column_stack([xs[rows, columns], ys[rows, columns]]))
    return result


def share_of_body(offshore, wet):
    result = numpy.zeros(offshore.shape)
    seen = numpy.zeros(offshore.shape, dtype=bool)
    rows, columns = offshore.shape
    for start in zip(*numpy.nonzero(wet)):
        if seen[start]:
            continue
        body, queue = [], deque([start])
        seen[start] = True
        while queue:
            row, column = queue.popleft()
            body.append((row, column))
            for near in ((row - 1, column), (row + 1, column), (row, column - 1), (row, column + 1)):
                if 0 <= near[0] < rows and 0 <= near[1] < columns and wet[near] and not seen[near]:
                    seen[near] = True
                    queue.append(near)
        index = tuple(numpy.array(body).T)
        greatest = float(offshore[index].max())
        if greatest > 0.0:
            result[index] = offshore[index] / greatest
    return result


def stream_fields(ground, points, elevation):
    speed = numpy.zeros(len(points))
    wet = numpy.nonzero(elevation < 0.0)[0]
    if len(wet):
        speed[wet] = ground_sample(points[wet], ["current"], ground, {"water_depth": -elevation[wet]})["current"]
    flowing = speed > 0.0
    return {
        "current": numpy.clip(speed / CURRENT_SPAN, 0.0, 1.0),
        "stream_depth": numpy.where(flowing, numpy.clip(-elevation / STREAM_DEPTH_SPAN, 0.0, 1.0), 0.0),
    }


def grain_near(ground, points, elevation, distance):
    millimetres = numpy.full(len(points), FINEST_GRAIN)
    near = numpy.nonzero(distance < WATER_REACH_SPAN)[0]
    if len(near):
        millimetres[near] = ground_sample(points[near], ["sediment_grain"], ground, {"water_depth": -elevation[near]})["sediment_grain"]
    return grain_field(millimetres)


def read_attribute(mesh, name, count):
    attribute = mesh.attributes.get(name)
    if attribute is None or attribute.domain != "POINT" or attribute.data_type != "FLOAT" or len(attribute.data) != count:
        return None
    values = numpy.zeros(count, dtype=numpy.float32)
    attribute.data.foreach_get("value", values)
    return values.astype(float)


def sediment_relief(mesh, values):
    from ..terrain import ground_form
    from . import riparian

    relief = read_attribute(mesh, ground_form.RELIEF_ATTRIBUTE, len(mesh.vertices))
    if relief is None or len(values["grain"]) != len(mesh.vertices):
        return
    formed = read_attribute(mesh, FORMED_RELIEF, len(mesh.vertices))
    if formed is None:
        formed = relief
        mesh_points.write_point_attribute(mesh, FORMED_RELIEF, formed)
    grain = grain_of_field(values["grain"])
    rough = numpy.where(grain < SEDIMENT_CLASSES["sand"][0], ground_form.ROUGHNESS["mud"],
                        numpy.where(grain < SEDIMENT_CLASSES["gravel"][0], ground_form.ROUGHNESS["soil"], ground_form.ROUGHNESS["gravel"]))
    low, high = (riparian.height(value) for value in SEDIMENT_BAND)
    shore = 1.0 - smoothstep(low, high, values["water_height"])
    mesh_points.write_point_attribute(mesh, ground_form.RELIEF_ATTRIBUTE, formed * (1.0 - shore) + rough * shore)
