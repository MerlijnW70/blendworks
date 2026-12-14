import numpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

from ...materials.timber import ABRASION_ATTRIBUTE, DUST_ATTRIBUTE, GLUE_ATTRIBUTE, GRIME_ATTRIBUTE, PATINA_ATTRIBUTE, SCUFF_ATTRIBUTE, WEAR_ATTRIBUTE
from .plane2d import bounds, inside, segment_distance

FRESH = (WEAR_ATTRIBUTE, ABRASION_ATTRIBUTE, SCUFF_ATTRIBUTE, DUST_ATTRIBUTE, GRIME_ATTRIBUTE, PATINA_ATTRIBUTE, GLUE_ATTRIBUTE)


def layers_of(bm):
    found = []
    for kind in ("float", "float_vector", "float_color", "color"):
        collection = getattr(bm.verts.layers, kind)
        found += [(name, collection[name]) for name in collection.keys() if not name.startswith(".")]
    return found


def affine(flat, values):
    design = numpy.column_stack([numpy.asarray(flat, dtype=float), numpy.ones(len(flat))])
    solution, *_ = numpy.linalg.lstsq(design, numpy.asarray(values, dtype=float), rcond=None)
    return solution


class Patch:
    def __init__(self, bm, face, region):
        self.face = face
        self.uv_layers = list(bm.loops.layers.uv.values())
        self.point_layers = layers_of(bm)
        self.entries = []
        for polygon in region:
            flat = [face.flat(vert.co) for vert in polygon.verts]
            triangles = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in flat]])
            values = {name: [numpy.array(vert[layer], dtype=float).ravel() for vert in polygon.verts] for name, layer in self.point_layers}
            maps = [affine(flat, [tuple(loop[layer].uv) for loop in polygon.loops]) for layer in self.uv_layers]
            self.entries.append({"flat": flat, "box": bounds(flat, 1e-9), "triangles": triangles, "values": values, "maps": maps,
                                 "material": polygon.material_index, "smooth": polygon.smooth})

    def owner(self, point):
        for index, entry in enumerate(self.entries):
            box = entry["box"]
            if box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3] and inside(point, entry["flat"]):
                return index
        return None

    def nearest(self, point):
        found = self.owner(point)
        if found is not None:
            return found
        gaps = [min(segment_distance(point, entry["flat"][k - 1], entry["flat"][k]) for k in range(len(entry["flat"]))) for entry in self.entries]
        return gaps.index(min(gaps))

    def weights(self, owner, point):
        entry = self.entries[owner]
        best = None
        for triangle in entry["triangles"]:
            a, b, c = (numpy.asarray(entry["flat"][k], dtype=float) for k in triangle)
            matrix = numpy.column_stack([b - a, c - a])
            s, t = numpy.linalg.solve(matrix, numpy.asarray(point, dtype=float) - a)
            weights = (1.0 - s - t, s, t)
            if best is None or min(weights) > min(best[1]):
                best = (triangle, weights)
        return list(zip(best[0], best[1]))

    def finish(self, owner, polygon, smooth=None):
        entry = self.entries[owner]
        polygon.material_index = entry["material"]
        polygon.smooth = entry["smooth"] if smooth is None else smooth
        for layer, solution in zip(self.uv_layers, entry["maps"]):
            for loop in polygon.loops:
                x, y = self.face.flat(loop.vert.co)
                loop[layer].uv = tuple(numpy.array([x, y, 1.0]) @ solution)

    def carry(self, vert, point, fresh):
        owner = self.nearest(point)
        mix = self.weights(owner, point)
        for name, layer in self.point_layers:
            value = sum(self.entries[owner]["values"][name][index] * weight for index, weight in mix)
            if fresh and name in FRESH:
                value = value * 0.0
            vert[layer] = float(value[0]) if len(value) == 1 else tuple(float(item) for item in value)
