"""Packed UV layouts remembered by their input (islands, corners and settings), in memory and on disk per Blender version, so identical parts pack once per machine."""

import hashlib
import os
import zipfile
from collections import OrderedDict
from pathlib import Path

import bpy
import numpy

KEPT_LAYOUTS = 32
CACHE_VARIABLE = "BLENDWORKS_CACHE"
FOLDER = "uv-packs"


def cache_folder(environ=None):
    environ = os.environ if environ is None else environ
    requested = environ.get(CACHE_VARIABLE, "").strip()
    root = Path(requested) if requested else Path(__file__).resolve().parents[4] / ".cache"
    return root / FOLDER / bpy.app.version_string.replace(" ", "_")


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


def apply(objects, found):
    for obj, flat in zip(objects, found):
        obj.data.uv_layers.active.uv.foreach_set("vector", flat)


class PackMemory:
    def __init__(self, kept=KEPT_LAYOUTS, folder=None):
        self.kept = kept
        self.layouts = OrderedDict()
        self.folder = folder

    def stored(self, key):
        return (self.folder or cache_folder()) / f"{key}.npz"

    def lookup(self, key, count):
        found = self.layouts.get(key)
        if found is None:
            found = self.read(key, count)
            if found is None:
                return None
            self.remember(key, found)
        self.layouts.move_to_end(key)
        return found

    def read(self, key, count):
        try:
            with numpy.load(self.stored(key)) as saved:
                found = [saved[f"layout{index}"] for index in range(count)]
        except (OSError, KeyError, ValueError, EOFError, zipfile.BadZipFile):
            return None
        return found if all(flat.dtype == numpy.float32 for flat in found) else None

    def write(self, key, found):
        path = self.stored(key)
        partial = path.with_name(f"{path.stem}.{os.getpid()}.partial.npz")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            numpy.savez(partial, **{f"layout{index}": flat for index, flat in enumerate(found)})
            os.replace(partial, path)
        except OSError:
            partial.unlink(missing_ok=True)

    def remember(self, key, found):
        self.layouts[key] = found
        self.layouts.move_to_end(key)
        while len(self.layouts) > self.kept:
            self.layouts.popitem(last=False)

    def keep(self, key, objects):
        found = [layout(obj) for obj in objects]
        self.remember(key, found)
        self.write(key, found)


PACKED = PackMemory()
