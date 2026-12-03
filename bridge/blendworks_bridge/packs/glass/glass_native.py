import ctypes

import numpy

from ...core import kernel_loader
from .glass_data import glass_type
from .glass_heat import CONVECTION, EMISSIVITY, PHONON_CONDUCTIVITY, SHOP_AIR, SOLID_LOG_VISCOSITY, SPECIFIC_HEAT, vft_constants

ENGINES = ("auto", "kernels", "python")
BLOW_FUNCTION = "bw_glass_blow"


class BlowLaw(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int64 if name in ("most_steps", "held", "smoothing_passes", "curvature_passes") else ctypes.c_double) for name in (
        "pressure", "most_seconds", "most_steps", "held", "swing", "until_diameter", "until_volume", "until_length", "longest_step", "strain_step",
        "smoothing_passes", "curvature_passes", "flattest", "pole_share", "vft_a", "vft_b", "vft_t0", "solid_log_viscosity",
        "density", "specific_heat", "emissivity", "convection", "shop_air", "conduction_base", "conduction_slope")]


SIGNATURE = [ctypes.POINTER(BlowLaw)] + [kernel_loader.BUFFER] * 5


def bound(core):
    if BLOW_FUNCTION not in core.functions:
        function = getattr(core.handle, BLOW_FUNCTION)
        function.argtypes = SIGNATURE
        function.restype = ctypes.c_int32
        core.functions[BLOW_FUNCTION] = function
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
            raise kernel_loader.KernelsMissing(f"the native kernel library lacks the glass blow; rebuild it with npm run build ({error})")
        return None


def blow_law(glass, pressure, until, most_seconds, held, swing, numerics):
    a, b, t0 = vft_constants(glass)
    base, slope = PHONON_CONDUCTIVITY
    return BlowLaw(
        pressure=pressure, most_seconds=most_seconds, most_steps=numerics["most_steps"], held=int(bool(held)), swing=swing,
        until_diameter=float(until.get("diameter", 0.0)), until_volume=float(until.get("volume", 0.0)), until_length=float(until.get("length", 0.0)),
        longest_step=numerics["longest_step"], strain_step=numerics["strain_step"], smoothing_passes=numerics["smoothing_passes"],
        curvature_passes=numerics["curvature_passes"], flattest=numerics["flattest"], pole_share=numerics["pole_share"],
        vft_a=a, vft_b=b, vft_t0=t0, solid_log_viscosity=SOLID_LOG_VISCOSITY, density=glass_type(glass)["density"],
        specific_heat=SPECIFIC_HEAT, emissivity=EMISSIVITY, convection=CONVECTION, shop_air=SHOP_AIR, conduction_base=base, conduction_slope=slope)


def native_blow(core, glass, values, pressure, until, most_seconds, held, swing, numerics):
    values = {key: numpy.array(value, dtype=numpy.float64) for key, value in values.items()}
    law = blow_law(glass, pressure, until, most_seconds, held, swing, numerics)
    out = numpy.zeros(2)
    walls = [values[key] for key in ("r", "z", "t", "T")]
    core.call(BLOW_FUNCTION, ctypes.byref(law), *[kernel_loader.describe(array) for array in walls], kernel_loader.describe(out))
    return values, float(out[0]), int(out[1])
