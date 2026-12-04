import ctypes
import os

import numpy

from ...core import kernel_loader

BUFFER = kernel_loader.BUFFER
SIGNATURES = {
    "bw_organic_envelope": [BUFFER, BUFFER, BUFFER, ctypes.c_int64, BUFFER],
    "bw_organic_finish": [BUFFER] * 8 + [ctypes.c_int64, ctypes.c_int64, BUFFER, BUFFER],
    "bw_organic_mesh": [BUFFER, BUFFER, BUFFER, BUFFER, kernel_loader.OUT, kernel_loader.OUT],
}
MOST_THREADS = 64


def core():
    found = kernel_loader.kernels()
    if found is None:
        return None
    for name, argtypes in SIGNATURES.items():
        if name in found.functions:
            continue
        function = getattr(found.handle, name, None)
        if function is None:
            return None
        function.argtypes = argtypes
        function.restype = ctypes.c_int32
        found.functions[name] = function
    return found


def threads():
    return max(1, min(MOST_THREADS, os.cpu_count() or 1))


def floats(array):
    return numpy.ascontiguousarray(array, dtype=numpy.float64).reshape(-1)


def envelope_field(grid, vertices, triangles):
    out = numpy.zeros(grid.count, dtype=numpy.float64)
    core().call("bw_organic_envelope", kernel_loader.describe(grid.spec()), kernel_loader.describe(floats(vertices)),
                kernel_loader.describe(numpy.ascontiguousarray(triangles, dtype=numpy.int32).reshape(-1)), threads(), kernel_loader.describe(out))
    return out.reshape(grid.shape)


def finish_field(grid, envelope, work):
    field = numpy.zeros(grid.count, dtype=numpy.float64)
    report = numpy.zeros(len(work.ops) * work.width, dtype=numpy.float64)
    arrays = [grid.spec(), floats(envelope), floats(work.ops), floats(work.shapes), floats(work.locks), floats(work.limits), *[floats(rows) for rows in work.room_rows()]]
    core().call("bw_organic_finish", *[kernel_loader.describe(array) for array in arrays], work.neighbours, threads(), kernel_loader.describe(field), kernel_loader.describe(report))
    return field.reshape(grid.shape), report.reshape(-1, work.width)


def iso_mesh(grid, field, vertex_room, triangle_room):
    spec, values = grid.spec(), floats(field)
    while True:
        vertices = numpy.zeros(vertex_room * 3, dtype=numpy.float64)
        triangles = numpy.zeros(triangle_room * 3, dtype=numpy.int32)
        counts = [ctypes.c_int64(0), ctypes.c_int64(0)]
        try:
            core().call("bw_organic_mesh", kernel_loader.describe(spec), kernel_loader.describe(values), kernel_loader.describe(vertices),
                        kernel_loader.describe(triangles), counts[0], counts[1])
        except kernel_loader.NativeError:
            if counts[0].value <= vertex_room and counts[1].value <= triangle_room:
                raise
            vertex_room, triangle_room = int(counts[0].value), int(counts[1].value)
            continue
        return vertices[:counts[0].value * 3].reshape(-1, 3), triangles[:counts[1].value * 3].reshape(-1, 3)
