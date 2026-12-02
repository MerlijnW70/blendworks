import ctypes

import numpy

from ...core import kernel_loader
from .cloth_contact import RECORD, Meshes, Pedestal, Sphere

ENGINES = ("auto", "kernels", "python")
STEP_FUNCTION = "bw_cloth_step"
MESHES, SPHERE, PEDESTAL = 0.0, 1.0, 2.0
QUERY = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_int64, ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double))
STATE_FIELDS = ("anchor", "clear", "plane_point", "plane_normal", "has_plane", "corner_point", "corner_normal", "has_corner")


class ClothLaw(ctypes.Structure):
    _fields_ = [("step", ctypes.c_double), ("damping", ctypes.c_double), ("pressure", ctypes.c_double), ("friction", ctypes.c_double),
                ("thickness", ctypes.c_double), ("passes", ctypes.c_int64), ("self_radius", ctypes.c_double), ("self_gap", ctypes.c_double)]


SIGNATURE = [ctypes.POINTER(ClothLaw)] + [kernel_loader.BUFFER] * 27 + [QUERY]


def bound(core):
    if STEP_FUNCTION not in core.functions:
        function = getattr(core.handle, STEP_FUNCTION)
        function.argtypes = SIGNATURE
        function.restype = ctypes.c_int32
        core.functions[STEP_FUNCTION] = function
    return core


def chosen_kernels(engine):
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {', '.join(ENGINES)}, got {engine!r}")
    if engine == "python":
        return None
    demanded = engine == "kernels" or kernel_loader.required()
    found = kernel_loader.require() if demanded else kernel_loader.kernels()
    if found is None:
        return None
    try:
        return bound(found)
    except AttributeError as error:
        if demanded:
            raise kernel_loader.KernelsMissing(f"the native kernel library lacks the cloth step; rebuild it with npm run build ({error})")
        return None


def collider_rows(colliders):
    rows, meshes = [], None
    for collider in colliders:
        if isinstance(collider, Meshes):
            if collider.tree is None:
                continue
            if meshes is not None:
                return None, None
            meshes = collider
            rows.append([MESHES, 0.0, 0.0, 0.0, 0.0])
        elif isinstance(collider, (Sphere, Pedestal)):
            rows.append([SPHERE if isinstance(collider, Sphere) else PEDESTAL, *collider.centre.tolist(), collider.radius])
        else:
            return None, None
    return numpy.ascontiguousarray(numpy.array(rows, dtype=numpy.float64).reshape(-1)), meshes


def indices(values):
    return numpy.ascontiguousarray(numpy.asarray(values).reshape(-1), dtype=numpy.int32)


def floats(values):
    return numpy.ascontiguousarray(numpy.asarray(values, dtype=numpy.float64).reshape(-1))


class NativeStep:
    def __init__(self, core, run, rows, meshes):
        cloth = run.cloth
        count = len(run.points)
        bending, distances = cloth.bending, cloth.distances
        order = numpy.concatenate(distances.groups)
        starts = numpy.cumsum([0] + [len(group) for group in distances.groups])
        contact = cloth.self_contact
        self.core = core
        self.meshes = meshes
        self.state = meshes if meshes is not None else Meshes([], count, 0.0)
        self.thickness = cloth.offset
        self.error = None
        self.query = QUERY(self.answer)
        self.static = [floats(cloth.masses), floats(run.inverse_mass), indices(run.pinned), floats(run.pin_positions), indices(bending.edges),
                       floats(bending.weights), floats(bending.inverse_area), floats(bending.diagonal()),
                       floats(numpy.zeros(0) if bending.curved is None else bending.curved), indices(cloth.triangles), indices(distances.edges[order]),
                       floats(distances.length[order]), floats(distances.compliance[order]), indices(starts),
                       floats(numpy.zeros(0) if contact is None else contact.rest), rows]
        self.described = [kernel_loader.describe(array) for array in self.static]
        self.described += [kernel_loader.describe(getattr(self.state, name)) for name in STATE_FIELDS]
        self.law = ClothLaw(run.step, run.settings.damping, 0.0, run.friction, cloth.offset, run.settings.passes,
                            0.0 if contact is None else contact.radius, 0.0 if contact is None else contact.gap)
        self.out = numpy.zeros(2)

    def answer(self, count, positions, records):
        try:
            found = numpy.ctypeslib.as_array(positions, (count, 3)).copy()
            numpy.ctypeslib.as_array(records, (count, RECORD))[:] = self.meshes.query(found, self.thickness)
            return 0
        except Exception as error:
            self.error = error
            return 1

    def advance(self, run, pressure):
        self.law.pressure = pressure
        for name in ("points", "velocity"):
            value = getattr(run, name)
            if not (value.flags.c_contiguous and value.flags.writeable and value.dtype == numpy.float64):
                setattr(run, name, numpy.ascontiguousarray(value, dtype=numpy.float64))
        arguments = [*self.described, kernel_loader.describe(run.points), kernel_loader.describe(run.velocity), kernel_loader.describe(self.out)]
        try:
            self.core.call(STEP_FUNCTION, ctypes.byref(self.law), *arguments, self.query)
        except kernel_loader.NativeError:
            if self.error is not None:
                raise self.error
            raise
        if self.out[1] >= 0.0 and run.cloth.self_contact is not None:
            run.cloth.self_contact.pairs = int(self.out[1])
        return float(self.out[0])


def stepper(run, engine):
    core = chosen_kernels(engine)
    if core is None:
        return None
    rows, meshes = collider_rows(run.cloth.colliders)
    if rows is None:
        if engine == "kernels":
            raise ValueError("the native cloth step handles one collision mesh group, spheres and pedestals")
        return None
    return NativeStep(core, run, rows, meshes)
