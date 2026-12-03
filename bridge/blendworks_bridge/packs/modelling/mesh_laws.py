import ctypes

import numpy

from ...core import kernel_loader

FUNCTION = "bw_mesh_laws"
DEGENERATE_AREA = 1e-12
FIELDS = ("vertices", "edges", "triangles", "euler", "open_edges", "overshared_edges", "flipped_edges", "degenerate_faces", "nonfinite",
          "bad_faces", "volume", "components", "least_area", "faces")
COUNTS = tuple(field for field in FIELDS if field not in ("volume", "least_area"))
SIGNATURE = [kernel_loader.BUFFER] * 5 + [ctypes.c_int64, kernel_loader.BUFFER]


def mesh_arrays(mesh):
    coords = numpy.empty(len(mesh.vertices) * 3, dtype=numpy.float64)
    mesh.vertices.foreach_get("co", coords)
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    triangles = numpy.empty(count * 3, dtype=numpy.int32)
    face_of = numpy.empty(count, dtype=numpy.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles)
    mesh.loop_triangles.foreach_get("polygon_index", face_of)
    loops = numpy.empty(len(mesh.loops), dtype=numpy.int32)
    mesh.loops.foreach_get("vertex_index", loops)
    sizes = numpy.empty(len(mesh.polygons), dtype=numpy.int32)
    mesh.polygons.foreach_get("loop_total", sizes)
    return coords, loops, sizes, triangles, face_of, len(mesh.polygons)


def bound(core):
    if FUNCTION not in core.functions:
        function = getattr(core.handle, FUNCTION)
        function.argtypes = SIGNATURE
        function.restype = ctypes.c_int32
        core.functions[FUNCTION] = function
    return core


def native():
    found = kernel_loader.require() if kernel_loader.required() else kernel_loader.kernels()
    if found is None:
        return None
    try:
        return bound(found)
    except AttributeError as error:
        if kernel_loader.required():
            raise kernel_loader.KernelsMissing(f"the native kernel library lacks the mesh laws; rebuild it with npm run build ({error})") from error
        return None


def laws_native(core, coords, loops, sizes, triangles, face_of, faces):
    out = numpy.zeros(len(FIELDS), dtype=numpy.float64)
    arrays = [kernel_loader.describe(array) for array in (coords, loops, sizes, triangles, face_of)]
    core.call(FUNCTION, *arrays, int(faces), kernel_loader.describe(out))
    return as_report(out)


def as_report(values):
    report = {field: float(value) for field, value in zip(FIELDS, values)}
    for field in COUNTS:
        report[field] = int(report[field])
    return report


def flattened(labels):
    while True:
        jumped = labels[labels]
        if numpy.array_equal(jumped, labels):
            return labels
        labels = jumped


def component_labels(count, edges):
    labels = numpy.arange(count)
    if not len(edges):
        return labels
    a, b = edges[:, 0], edges[:, 1]
    while True:
        low = numpy.minimum(labels[a], labels[b])
        numpy.minimum.at(labels, labels[a], low)
        numpy.minimum.at(labels, labels[b], low)
        labels = flattened(labels)
        if numpy.array_equal(labels[a], labels[b]):
            return labels


def face_edges(loops, sizes, count):
    starts = numpy.concatenate([[0], numpy.cumsum(sizes)[:-1]]).astype(numpy.int64) if len(sizes) else numpy.zeros(0, dtype=numpy.int64)
    owner = numpy.repeat(numpy.arange(len(sizes)), sizes)
    position = numpy.arange(len(loops)) - starts[owner] if len(loops) else numpy.zeros(0, dtype=numpy.int64)
    following = starts[owner] + (position + 1) % numpy.maximum(sizes[owner], 1)
    corners = loops.astype(numpy.int64)
    inside = (corners >= 0) & (corners < count)
    bad = numpy.zeros(len(sizes), dtype=bool)
    numpy.logical_or.at(bad, owner, ~inside)
    bad |= sizes < 3
    pairs = numpy.unique(owner.astype(numpy.int64) * (count + 1) + numpy.clip(corners, -1, count))
    distinct = numpy.bincount(pairs // (count + 1), minlength=len(sizes))
    bad |= distinct != sizes
    keep = ~bad[owner]
    return corners[keep], corners[following[keep]], int(bad.sum()), int((~bad).sum())


def laws_python(coords, loops, sizes, triangles, face_of, faces):
    points = coords.reshape(-1, 3)
    count = len(points)
    corners = triangles.reshape(-1, 3).astype(numpy.int64)
    inside = numpy.all((corners >= 0) & (corners < count), axis=1)
    distinct = (corners[:, 0] != corners[:, 1]) & (corners[:, 1] != corners[:, 2]) & (corners[:, 0] != corners[:, 2])
    sound = inside & distinct
    kept, owners = corners[sound], face_of[sound]
    starts, ends, bad_faces, good_faces = face_edges(loops, sizes, count)
    keys = numpy.stack([numpy.minimum(starts, ends), numpy.maximum(starts, ends)], axis=1)
    unique, inverse, uses = numpy.unique(keys, axis=0, return_inverse=True, return_counts=True)
    forward = numpy.bincount(inverse.reshape(-1), weights=(starts < ends).astype(numpy.float64), minlength=len(unique))
    referenced = numpy.unique(starts)
    labels = component_labels(count, unique)
    a, b, c = points[kept[:, 0]], points[kept[:, 1]], points[kept[:, 2]]
    with numpy.errstate(invalid="ignore", over="ignore"):
        areas = numpy.bincount(owners, weights=numpy.linalg.norm(numpy.cross(b - a, c - a), axis=1) / 2.0, minlength=faces) if faces else numpy.zeros(0)
        volume = float(numpy.einsum("ij,ij->i", a, numpy.cross(b, c)).sum() / 6.0)
    return {
        "vertices": len(referenced),
        "edges": len(unique),
        "triangles": len(kept),
        "euler": len(referenced) - len(unique) + good_faces,
        "open_edges": int((uses == 1).sum()),
        "overshared_edges": int((uses > 2).sum()),
        "flipped_edges": int(((uses == 2) & (forward != 1)).sum()),
        "degenerate_faces": int((~(areas > DEGENERATE_AREA)).sum()),
        "nonfinite": int((~numpy.all(numpy.isfinite(points), axis=1)).sum()),
        "bad_faces": bad_faces,
        "volume": volume,
        "components": len(numpy.unique(labels[referenced])),
        "least_area": float(areas.min()) if len(areas) and numpy.isfinite(areas.min()) else 0.0,
        "faces": int(faces),
    }


def mesh_laws(mesh, engine="auto"):
    arrays = mesh_arrays(mesh)
    core = native() if engine != "python" else None
    if core is not None:
        return laws_native(core, *arrays)
    return laws_python(*arrays)
