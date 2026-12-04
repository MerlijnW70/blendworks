import ctypes

import numpy

from ...core import kernel_loader

SIGNATURES = {
    "bw_grid_cut": [ctypes.c_int64, ctypes.c_int64] + [kernel_loader.BUFFER] * 4,
    "bw_label_regions": [ctypes.c_int64, ctypes.c_int64, kernel_loader.BUFFER, ctypes.c_int64, kernel_loader.BUFFER, kernel_loader.OUT],
    "bw_distance_field": [ctypes.c_int64, ctypes.c_int64, kernel_loader.BUFFER, kernel_loader.BUFFER],
    "bw_fill_triangles": [ctypes.c_int64, ctypes.c_int64, kernel_loader.BUFFER, kernel_loader.BUFFER],
}


def core():
    found = kernel_loader.require()
    for name, argtypes in SIGNATURES.items():
        if name in found.functions:
            continue
        try:
            function = getattr(found.handle, name)
        except AttributeError as error:
            raise kernel_loader.KernelsMissing(f"the native kernel library lacks the photo measuring kernels; rebuild it with npm run build ({error})") from error
        function.argtypes = argtypes
        function.restype = ctypes.c_int32
        found.functions[name] = function
    return found


def as_mask(mask):
    return numpy.ascontiguousarray(mask, dtype=numpy.int32)


def grid_cut(terminal, right, down):
    rows, columns = terminal.shape
    labels = numpy.zeros((rows, columns), dtype=numpy.int32)
    buffers = [numpy.ascontiguousarray(value, dtype=numpy.float64) for value in (terminal, right, down)]
    core().call("bw_grid_cut", rows, columns, *[kernel_loader.describe(value) for value in buffers], kernel_loader.describe(labels))
    return labels.astype(bool)


def label_regions(mask, diagonal=True):
    rows, columns = mask.shape
    labels = numpy.zeros((rows, columns), dtype=numpy.int32)
    count = ctypes.c_int64(0)
    core().call("bw_label_regions", rows, columns, kernel_loader.describe(as_mask(mask)), int(diagonal), kernel_loader.describe(labels), ctypes.byref(count))
    return labels, int(count.value)


def distance_field(mask):
    rows, columns = mask.shape
    out = numpy.zeros((rows, columns), dtype=numpy.float64)
    core().call("bw_distance_field", rows, columns, kernel_loader.describe(as_mask(mask)), kernel_loader.describe(out))
    return out


def filled_triangles(corners, shape):
    rows, columns = shape
    mask = numpy.zeros((rows, columns), dtype=numpy.int32)
    flat = numpy.ascontiguousarray(numpy.asarray(corners, dtype=numpy.float64).reshape(-1))
    if len(flat):
        core().call("bw_fill_triangles", rows, columns, kernel_loader.describe(flat), kernel_loader.describe(mask))
    return mask.astype(bool)
