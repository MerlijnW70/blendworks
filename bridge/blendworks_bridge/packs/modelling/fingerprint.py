import hashlib
import struct

import numpy

QUANTUM = 1e-5
ANGLE_QUANTUM = 1e-6
DIGEST_BYTES = 8
UNSEEN_TYPES = ("CAMERA", "LIGHT", "LIGHT_PROBE", "SPEAKER")
MOST_NAMES = 40
NONFINITE = numpy.iinfo(numpy.int64).min
MOST_CACHED = 50000
MESH_DIGESTS = {}


def hexed(digest):
    return f"0x{digest.hex()}"


def hasher():
    return hashlib.blake2b(digest_size=DIGEST_BYTES)


def quantized(values, quantum=QUANTUM):
    array = numpy.asarray(values, dtype=numpy.float64)
    finite = numpy.isfinite(array)
    if finite.all():
        return numpy.rint(array / quantum).astype("<i8").tobytes()
    steps = numpy.rint(numpy.where(finite, array, 0.0) / quantum).astype("<i8")
    steps[~finite] = NONFINITE
    return steps.tobytes()


def text(value):
    data = str(value).encode("utf-8")
    return struct.pack("<I", len(data)) + data


def mesh_digest(mesh):
    digest = hasher()
    coords = numpy.empty(len(mesh.vertices) * 3, dtype=numpy.float32)
    mesh.vertices.foreach_get("co", coords)
    loops = numpy.empty(len(mesh.loops), dtype=numpy.int32)
    mesh.loops.foreach_get("vertex_index", loops)
    sizes = numpy.empty(len(mesh.polygons), dtype=numpy.int32)
    mesh.polygons.foreach_get("loop_total", sizes)
    edges = numpy.empty(len(mesh.edges) * 2, dtype=numpy.int32)
    mesh.edges.foreach_get("vertices", edges)
    raw = hasher()
    for part in (struct.pack("<qqqq", len(coords), len(loops), len(sizes), len(edges)), coords.tobytes(), loops.tobytes(), sizes.tobytes(), edges.tobytes()):
        raw.update(part)
    key = raw.digest()
    if key not in MESH_DIGESTS:
        if len(MESH_DIGESTS) > MOST_CACHED:
            MESH_DIGESTS.clear()
        for part in (struct.pack("<qqqq", len(coords), len(loops), len(sizes), len(edges)), quantized(coords), loops.astype("<i4").tobytes(),
                     sizes.astype("<i4").tobytes(), edges.astype("<i4").tobytes()):
            digest.update(part)
        MESH_DIGESTS[key] = digest.digest()
    return MESH_DIGESTS[key]


def curve_digest(curve):
    digest = hasher()
    for spline in curve.splines:
        points = [tuple(point.co) for point in spline.points] + [tuple(point.co) for point in spline.bezier_points]
        digest.update(text(spline.type) + struct.pack("<?", spline.use_cyclic_u) + quantized(points))
    return digest.digest()


def geometry_digest(obj, cache):
    data = obj.data
    if data is None:
        return b""
    key = (obj.type, data.name, getattr(data, "library", None) is not None)
    if key not in cache:
        if obj.type == "MESH":
            cache[key] = mesh_digest(data)
        elif obj.type in ("CURVE", "FONT") and hasattr(data, "splines"):
            cache[key] = curve_digest(data)
        else:
            cache[key] = text(data.name)
    return cache[key]


def placements(objects):
    if not objects:
        return []
    rows = numpy.array([obj.matrix_world for obj in objects], dtype=numpy.float64)[:, :3, :]
    turns = numpy.frombuffer(quantized(rows[:, :, :3], ANGLE_QUANTUM), dtype="<i8").reshape(len(objects), 9)
    places = numpy.frombuffer(quantized(rows[:, :, 3]), dtype="<i8").reshape(len(objects), 3)
    return [turn.tobytes() + place.tobytes() for turn, place in zip(turns, places)]


def object_digest(obj, cache, placed):
    materials = "|".join(slot.material.name if slot.material else "" for slot in obj.material_slots)
    modifiers = "|".join(f"{modifier.type}:{modifier.name}:{modifier.show_render}" for modifier in obj.modifiers)
    parent = obj.parent.name if obj.parent else ""
    described = text("|".join((obj.type, parent, materials, modifiers, str(obj.hide_render), str(obj.hide_get()))))
    return hashlib.blake2b(described + geometry_digest(obj, cache) + placed, digest_size=DIGEST_BYTES).digest()


def seen(obj):
    return obj.type not in UNSEEN_TYPES


def object_digests(objects):
    cache = {}
    kept = [obj for obj in objects if seen(obj)]
    return {obj.name: (object_digest(obj, cache, placed), geometry_digest(obj, cache)) for obj, placed in zip(kept, placements(kept))}


def scene_fingerprint(digests):
    digest = hasher()
    for name in sorted(digests):
        digest.update(text(name) + digests[name][0])
    return hexed(digest.digest())


def changes(before, after):
    names = [name for name in sorted(dict.fromkeys([*before, *after])) if before.get(name, (None,))[0] != after.get(name, (None,))[0]]
    digest = hasher()
    for name in names:
        digest.update(text(name) + (after[name][0] if name in after else b"removed"))
    return names, hexed(digest.digest())


def receipt(before, after):
    names, changed = changes(before, after)
    entry = {"fingerprint": scene_fingerprint(after), "changed_fingerprint": changed, "changed_count": len(names), "changed": names[:MOST_NAMES]}
    if len(names) > MOST_NAMES:
        entry["changed_more"] = len(names) - MOST_NAMES
    return entry
