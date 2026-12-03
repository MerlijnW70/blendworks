import numpy

from . import glass_elementary as elementary

from .glass_data import glass_type
from .glass_heat import cooled, thermal_diffusivity, viscosity
from .glass_native import chosen_kernels, native_blow
from .glass_wall import cavity_volume, curvatures, glass_volume, normals, segment_lengths, surfaces

MOST_STEPS = 20000
MEMBRANE_SOURCE = "thin viscous membrane: meridional stress P R2 / 2t, hoop stress (P R2 / t)(1 - R2 / 2R1), Trouton plane-stress strain rate (2 s_hoop - s_along) / 6 eta; a sphere gives dR/dt = P R^2 / (12 eta t), a tube P R^2 / (4 eta t)"
LONGEST_STEP = 0.05
STRAIN_STEP = 0.01
SMOOTHING_PASSES = 2
CURVATURE_PASSES = 4
FLATTEST = 4.0
GRAVITY = 9.81
POLE_SHARE = 0.2
SWING_SOURCE = "process: the blower lets the bubble hang or swings it in the swing pit; the weight of the glass below (and the swing's centrifugal pull, several g) stretches the wall along its length"


def hanging_stress(r, z, t, density, swing):
    if swing <= 0.0:
        return numpy.zeros_like(r)
    lengths = numpy.hypot(numpy.diff(r), numpy.diff(z))
    mean_r = (r[1:] + r[:-1]) / 2.0
    mean_t = (t[1:] + t[:-1]) / 2.0
    weight = numpy.concatenate([[0.0], numpy.cumsum(2.0 * numpy.pi * mean_r * lengths * mean_t)]) * density * GRAVITY * swing
    scale = max(float(r.max()), 1e-4)
    return weight / (2.0 * numpy.pi * numpy.maximum(r, POLE_SHARE * scale) * t)


def strain_rates(r, z, t, pressure, eta, pull=0.0):
    meridional, hoop = curvatures(r, z)
    meridional, hoop = smoothed(meridional, CURVATURE_PASSES), smoothed(hoop, CURVATURE_PASSES)
    scale = max(float(r.max()), 1e-4)
    hoop = numpy.maximum(hoop, 1.0 / (FLATTEST * scale))
    meridional = numpy.clip(meridional, 0.05 * hoop, FLATTEST * hoop)
    along_stress = pressure / (2.0 * t * hoop) + pull
    hoop_stress = pressure / (t * hoop) * (1.0 - meridional / (2.0 * hoop))
    along_rate = (2.0 * along_stress - hoop_stress) / (6.0 * eta)
    hoop_rate = (2.0 * hoop_stress - along_stress) / (6.0 * eta)
    return along_rate, hoop_rate, hoop


def smoothed(values, passes=SMOOTHING_PASSES):
    out = values.copy()
    for _ in range(passes):
        padded = numpy.concatenate([[out[1]], out, [out[-2]]])
        out = 0.25 * padded[:-2] + 0.5 * padded[1:-1] + 0.25 * padded[2:]
    return out


def conducted(glass, temperature, values, seconds):
    spacing = numpy.maximum(segment_lengths(values["r"], values["z"]), 1e-6)
    diffusivity = thermal_diffusivity(glass, (temperature[1:] + temperature[:-1]) / 2.0)
    passes = int(numpy.ceil(float(diffusivity.max()) * seconds / (0.25 * float(spacing.min()) ** 2)))
    if passes == 0:
        return temperature
    step = seconds / passes
    out = temperature.copy()
    for _ in range(min(passes, 200)):
        flow = diffusivity * numpy.diff(out) / spacing
        middle = numpy.maximum((numpy.concatenate([[spacing[0]], spacing]) + numpy.concatenate([spacing, [spacing[-1]]])) / 2.0, 1e-6)
        change = numpy.zeros_like(out)
        change[:-1] += flow
        change[1:] -= flow
        out = out + change * step / middle
    return out


def outer_diameter(values):
    outer, _ = surfaces(values)
    return float(2.0 * outer[:, 0].max())


def outer_length(values):
    outer, _ = surfaces(values)
    return float(outer[:, 1].max() - outer[:, 1].min())


def reached(values, until):
    if "diameter" in until and outer_diameter(values) >= until["diameter"]:
        return True
    if "length" in until and outer_length(values) >= until["length"]:
        return True
    return "volume" in until and cavity_volume(values) >= until["volume"]


def rebuilt(r, lengths, z_top):
    dr = numpy.diff(r)
    dz = numpy.sqrt(numpy.maximum(lengths ** 2 - dr ** 2, (0.05 * lengths) ** 2))
    z = numpy.concatenate([[0.0], numpy.cumsum(dz)])
    return z - z[-1] + z_top


NUMERICS = {"most_steps": MOST_STEPS, "longest_step": LONGEST_STEP, "strain_step": STRAIN_STEP, "smoothing_passes": SMOOTHING_PASSES,
            "curvature_passes": CURVATURE_PASSES, "flattest": FLATTEST, "pole_share": POLE_SHARE}


def blow(glass, values, pressure, until, most_seconds, held=True, swing=0.0, engine="auto"):
    core = chosen_kernels(engine)
    if core is None:
        values, elapsed, steps = python_blow(glass, values, pressure, until, most_seconds, held, swing)
    else:
        values, elapsed, steps = native_blow(core, glass, values, pressure, until, most_seconds, held, swing, NUMERICS)
    return values, {"engine": "python" if core is None else "kernels", "seconds": round(elapsed, 3), "steps": steps,
                    "diameter": round(outer_diameter(values), 5), "length": round(outer_length(values), 5), "cavity_volume_ml": round(cavity_volume(values) * 1e6, 3)}


def python_blow(glass, values, pressure, until, most_seconds, held, swing):
    values = {key: value.copy() for key, value in values.items()}
    lengths = segment_lengths(values["r"], values["z"])
    top = float(values["z"][-1])
    elapsed, steps = 0.0, 0
    while elapsed < most_seconds and steps < MOST_STEPS and not reached(values, until):
        r, z, t = values["r"], values["z"], values["t"]
        pull = hanging_stress(r, z, t, glass_type(glass)["density"], swing)
        along_rate, hoop_rate, _ = strain_rates(r, z, t, pressure, viscosity(glass, values["T"]), pull)
        along_rate, hoop_rate = smoothed(along_rate), smoothed(hoop_rate)
        if held:
            hoop_rate[-1] = 0.0
        fastest = max(float(numpy.abs(along_rate).max()), float(numpy.abs(hoop_rate).max()), 1e-12)
        step = min(LONGEST_STEP, STRAIN_STEP / fastest, most_seconds - elapsed)
        values["r"] = r * elementary.exp(hoop_rate * step)
        values["r"][0] = 0.0
        lengths = lengths * elementary.exp((along_rate[1:] + along_rate[:-1]) / 2.0 * step)
        values["z"] = rebuilt(values["r"], lengths, top)
        values["t"] = t * elementary.exp(-(along_rate + hoop_rate) * step)
        values["T"] = conducted(glass, cooled(glass, values["T"], values["t"], step), values, step)
        elapsed += step
        steps += 1
    return values, elapsed, steps
