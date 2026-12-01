"""Packed UV layouts remembered by their input: islands, corners and settings, so identical parts pack once."""

import hashlib
from collections import OrderedDict

import numpy

KEPT_LAYOUTS = 32


def layout(obj):
    data = obj.data.uv_layers.active.uv
    flat = numpy.empty(len(data) * 2, dtype=numpy.float32)
    data.foreach_get("vector", flat)
    return flat


def topology(obj):
    mesh = obj.data
    corners = numpy.empty(len(mesh.loops), dtype=numpy.int32)
    mesh.loops.foreach_get("vertex_index", corners)
    starts = numpy.empty(len(mesh.polygons), dtype=numpy.int32)
    mesh.polygons.foreach_get("loop_start", starts)
    return corners, starts


def key_of(objects, settings):
    digest = hashlib.sha256(repr(settings).encode())
    for obj in objects:
        corners, starts = topology(obj)
        for array in (layout(obj), corners, starts):
            digest.update(numpy.int64(array.size).tobytes())
            digest.update(array.tobytes())
    return digest.hexdigest()


class PackMemory:
    def __init__(self, kept=KEPT_LAYOUTS):
        self.kept = kept
        self.layouts = OrderedDict()

    def recall(self, key, objects):
        found = self.layouts.get(key)
        if found is None:
            return False
        self.layouts.move_to_end(key)
        for obj, flat in zip(objects, found):
            obj.data.uv_layers.active.uv.foreach_set("vector", flat)
        return True

    def keep(self, key, objects):
        self.layouts[key] = [layout(obj) for obj in objects]
        self.layouts.move_to_end(key)
        while len(self.layouts) > self.kept:
            self.layouts.popitem(last=False)


PACKED = PackMemory()
