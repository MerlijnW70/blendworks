import ctypes

import numpy

from ...core import kernel_loader

BUFFER = kernel_loader.BUFFER
SIGNATURES = {
    "bw_label_regions": [ctypes.c_int64, ctypes.c_int64, BUFFER, ctypes.c_int64, BUFFER, kernel_loader.OUT],
    "bw_iso_outline": [ctypes.c_int64, ctypes.c_int64, BUFFER, ctypes.c_double, ctypes.c_int64, ctypes.c_int64, BUFFER, kernel_loader.OUT],
    "bw_edge_refine": [ctypes.c_int64, ctypes.c_int64, BUFFER, BUFFER, BUFFER, ctypes.c_double, ctypes.c_double, BUFFER],
}
REFINED_RECORD = 4


def core():
    found = kernel_loader.require()
    for name, argtypes in SIGNATURES.items():
        if name in found.functions:
            continue
        try:
            function = getattr(found.handle, name)
        except AttributeError as error:
            raise kernel_loader.KernelsMissing(f"the native kernel library lacks the photo segmentation kernels; rebuild it with npm run build ({error})") from error
        function.argtypes = argtypes
        function.restype = ctypes.c_int32
        found.functions[name] = function
    return found


def floats(array):
    return numpy.ascontiguousarray(array, dtype=numpy.float64)


def label_regions(mask, diagonal=True):
    rows, columns = mask.shape
    labels = numpy.zeros((rows, columns), dtype=numpy.int32)
    count = ctypes.c_int64(0)
    core().call("bw_label_regions", rows, columns, kernel_loader.describe(numpy.ascontiguousarray(mask, dtype=numpy.int32)), int(diagonal),
                kernel_loader.describe(labels), ctypes.byref(count))
    return labels, int(count.value)


def iso_outline(field, level, start, capacity):
    rows, columns = field.shape
    out = numpy.zeros(2 * capacity, dtype=numpy.float64)
    count = ctypes.c_int64(0)
    core().call("bw_iso_outline", rows, columns, kernel_loader.describe(floats(field)), float(level), int(start[0]), int(start[1]),
                kernel_loader.describe(out), ctypes.byref(count))
    return out[:2 * count.value].reshape(-1, 2)


def edge_refine(gray, points, normals, reach, least_strength):
    rows, columns = gray.shape
    out = numpy.zeros(len(points) * REFINED_RECORD, dtype=numpy.float64)
    core().call("bw_edge_refine", rows, columns, kernel_loader.describe(floats(gray)), kernel_loader.describe(floats(points).ravel()),
                kernel_loader.describe(floats(normals).ravel()), float(reach), float(least_strength), kernel_loader.describe(out))
    return out.reshape(-1, REFINED_RECORD)
