import ctypes
import os

import numpy

from ...core import kernel_loader

FUNCTION = "bw_cad_pairs"
RECORD = 3
MOST_THREADS = 64
SIGNATURE = [kernel_loader.BUFFER] * 4 + [ctypes.c_double, ctypes.c_double, ctypes.c_int64, ctypes.c_int64, kernel_loader.BUFFER]


class KernelMissing(RuntimeError):
    pass


def bound():
    core = kernel_loader.kernels()
    if core is None:
        raise KernelMissing("the native kernel library is not built; run npm run build")
    if FUNCTION not in core.functions:
        try:
            function = getattr(core.handle, FUNCTION)
        except AttributeError as error:
            raise KernelMissing(f"the native kernel library lacks {FUNCTION}; rebuild it with npm run build") from error
        function.argtypes = SIGNATURE
        function.restype = ctypes.c_int32
        core.functions[FUNCTION] = function
    return core


def packed(meshes):
    coords = numpy.ascontiguousarray(numpy.concatenate([vertices.reshape(-1) for vertices, _ in meshes]).astype(numpy.float64))
    triangles = numpy.ascontiguousarray(numpy.concatenate([faces.reshape(-1) for _, faces in meshes]).astype(numpy.int32))
    vertex_starts = numpy.concatenate([[0], numpy.cumsum([len(vertices) for vertices, _ in meshes])]).astype(numpy.int32)
    triangle_starts = numpy.concatenate([[0], numpy.cumsum([len(faces) for _, faces in meshes])]).astype(numpy.int32)
    return coords, triangles, vertex_starts, triangle_starts


def pair_table(meshes, reach, finest, rows, threads=None):
    core = bound()
    count = len(meshes)
    out = numpy.zeros(count * (count - 1) // 2 * RECORD, dtype=numpy.float64)
    if count < 2:
        return out.reshape(-1, RECORD)
    arrays = [kernel_loader.describe(array) for array in packed(meshes)]
    core.call(FUNCTION, *arrays, float(reach), float(finest), int(rows), threads or max(1, min(MOST_THREADS, os.cpu_count() or 1)), kernel_loader.describe(out))
    return out.reshape(-1, RECORD)
