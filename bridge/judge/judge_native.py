import ctypes
import hashlib
import os
import tempfile
from array import array

ABI_VERSION = 5
KIND_FLOAT64 = 1
KIND_INT32 = 3
MOST_THREADS = 64
STATE = {"core": None, "reason": "no kernel library was given"}


class Buffer(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("len", ctypes.c_uint64), ("kind", ctypes.c_uint32), ("item_size", ctypes.c_uint32), ("contiguous", ctypes.c_uint32), ("writable", ctypes.c_uint32)]


def describe(values):
    kind = KIND_FLOAT64 if values.typecode == "d" else KIND_INT32
    address, length = values.buffer_info()
    return Buffer(address if length else None, length, kind, values.itemsize, 1, 1)


def loadable_copy(path):
    with open(path, "rb") as handle:
        data = handle.read()
    stem, suffix = os.path.splitext(os.path.basename(path))
    target = os.path.join(tempfile.gettempdir(), f"{stem}-{hashlib.sha256(data).hexdigest()[:20]}{suffix}")
    if not os.path.isfile(target):
        partial = f"{target}.{os.getpid()}.part"
        with open(partial, "wb") as handle:
            handle.write(data)
        os.replace(partial, target)
    return target


def use(path):
    STATE.update(core=None, reason="no kernel library was given")
    if not path:
        return
    if not os.path.isfile(path):
        STATE["reason"] = f"no kernel library at {path}"
        return
    try:
        handle = ctypes.CDLL(loadable_copy(path))
        handle.bw_abi_version.restype = ctypes.c_uint32
        if int(handle.bw_abi_version()) != ABI_VERSION:
            STATE["reason"] = f"the kernel library at {path} has another ABI version"
            return
        pointer = ctypes.POINTER(Buffer)
        handle.bw_judge_visibility.argtypes = [ctypes.c_int64, pointer, pointer, pointer, pointer, ctypes.c_double, ctypes.c_double, pointer, pointer]
        handle.bw_judge_visibility.restype = ctypes.c_int32
        handle.bw_last_error.argtypes = [ctypes.c_char_p, ctypes.c_uint64]
        handle.bw_last_error.restype = ctypes.c_uint64
    except (OSError, AttributeError) as error:
        STATE["reason"] = f"the kernel library at {path} did not load: {error}"
        return
    STATE.update(core=handle, reason=None)


def available():
    return STATE["core"] is not None


def engine():
    return "native" if available() else "python"


def last_error(handle):
    size = int(handle.bw_last_error(None, 0))
    text = ctypes.create_string_buffer(size + 1)
    handle.bw_last_error(text, size + 1)
    return text.value.decode("utf-8", "replace")


def visible_flags(vertices, triangles, faces, directions, epsilon, tolerance, tested):
    handle = STATE["core"]
    flat_vertices = array("d", [value for vertex in vertices for value in vertex])
    flat_triangles = array("i", [vertex for triangle in triangles for vertex in triangle])
    flat_directions = array("d", [value for direction in directions for value in direction])
    out = array("i", [0]) * len(tested)
    kept = [flat_vertices, flat_triangles, array("i", faces), flat_directions, array("i", tested), out]
    buffers = [describe(values) for values in kept]
    threads = max(1, min(MOST_THREADS, os.cpu_count() or 1))
    code = handle.bw_judge_visibility(threads, *[ctypes.byref(buffer) for buffer in buffers[:4]], float(epsilon), float(tolerance), ctypes.byref(buffers[4]), ctypes.byref(buffers[5]))
    if code != 0:
        raise RuntimeError(f"the native visibility kernel failed: {last_error(handle)}")
    return [bool(flag) for flag in out]
