import math

import numpy

from .glass_blowing import smoothed
from .glass_canes import birth_record
from .glass_heat import viscosity
from .glass_wall import arrays, curvatures, normals

SURFACE_TENSION = 0.3
LEVELLING_SOURCES = {
    "surface_tension": "soda-lime melt about 0.315 N/m near 1300 C (secondary, Wikipedia: Soda-lime glass); lead glass 0.25-0.30 estimate; 0.3 N/m used",
    "levelling": "S. E. Orchard, On surface levelling in viscous liquids and gels, Appl. Sci. Res. A11 (1962) 451: a sine ridge of wave number k on a film h deep decays at gamma k / (2 eta) (sinh 2kh - 2kh) / (cosh 2kh + 2 (kh)^2 + 1)",
    "optic_mould": "process: the gather is pushed into a ribbed dip mould; the ribs press into the outer skin, the inner surface stays round, and later blowing stretches them while surface tension levels them",
}
MOULD_EDGE = 0.1
STEEPEST_RIDGE = 0.08
STEEPEST_RIDGE_SOURCE = "estimate: optic dip moulds have rounded flutes and the hot skin only partly fills them, so a moulded rib stands at most about a twelfth of its wavelength; finer ribs near the base pole fade with it"


def moulded(piece, count, depth, reach):
    values = arrays(piece["wall"])
    span = (values["u"] - values["u"][0]) / max(float(values["u"][-1] - values["u"][0]), 1e-12)
    pressed = numpy.clip((reach - span) / MOULD_EDGE + 0.5, 0.0, 1.0)
    relative = pressed * min(depth, 0.45 * float(values["t"].min())) / numpy.maximum(values["t"], 1e-9)
    piece["births"].append(birth_record(values))
    piece.setdefault("ribs", []).append({"count": count, "birth": len(piece["births"]) - 1, "relative": [round(float(value), 9) for value in relative]})
    piece["history"].append("optic")
    return piece, {"ribs": count, "depth": round(float((relative * values["t"]).max()), 6)}


def levelling_rate(count, radius, thickness, eta):
    k = count / numpy.maximum(radius, 1e-4)
    kh = numpy.minimum(k * thickness, 20.0)
    shape = (numpy.sinh(2.0 * kh) - 2.0 * kh) / (numpy.cosh(2.0 * kh) + 2.0 * kh ** 2 + 1.0)
    return SURFACE_TENSION * k / (2.0 * eta) * shape


def levelled(piece, before, seconds):
    if seconds <= 0.0 or not piece.get("ribs"):
        return piece
    after = arrays(piece["wall"])
    for rib in piece["ribs"]:
        birth_u = numpy.asarray(piece["births"][rib["birth"]]["u"])
        rates = []
        for state in (before, after):
            sampled = {key: numpy.interp(birth_u, state["u"], state[key]) for key in ("r", "t", "T")}
            rates.append(levelling_rate(rib["count"], sampled["r"], sampled["t"], viscosity(piece["glass"], sampled["T"])))
        decay = numpy.exp(-0.5 * (rates[0] + rates[1]) * seconds)
        rib["relative"] = [round(float(value), 9) for value in numpy.asarray(rib["relative"]) * decay]
    return piece


def turned_since(piece, birth, values, u):
    now = numpy.interp(u, values["u"], values["twist"])
    then = numpy.interp(u, birth["u"], birth["twist"])
    return now - then


BEND_SHARE = 0.5
BEND_SOURCE = "geometry: a rib standing out further than half the bend radius of the wall's meridian would fold its own surface; at tight necks and shoulders the rib is limited to that"


def bend_radius(values, u):
    meridional, _ = curvatures(values["r"], values["z"])
    bend = numpy.abs(smoothed(meridional, 4))
    return 1.0 / max(float(numpy.interp(u, values["u"], bend)), 1e-6)


def rib_offset(piece, values, u, depth, angles):
    offset = numpy.zeros_like(angles)
    if not numpy.isfinite(u):
        return offset
    thickness = float(numpy.interp(u, values["u"], values["t"]))
    radius = float(numpy.interp(u, values["u"], values["r"]))
    for rib in piece.get("ribs", []):
        birth = piece["births"][rib["birth"]]
        relative = float(numpy.interp(u, birth["u"], rib["relative"]))
        if relative <= 0.0:
            continue
        phase = 2.0 * math.pi * float(turned_since(piece, birth, values, u))
        height = min(relative * thickness, STEEPEST_RIDGE * 2.0 * math.pi * radius / rib["count"], BEND_SHARE * bend_radius(values, u))
        inside = float(numpy.interp(u, birth["u"], rib.get("inside", numpy.zeros(len(birth["u"])))))
        weight = (1.0 + depth) / 2.0 * (1.0 - inside) - (1.0 - depth) / 2.0 * inside
        offset += weight * height * numpy.cos(rib["count"] * (angles - phase))
    return offset


def rib_displacement(piece, tags):
    values = arrays(piece["wall"])
    nr_all, nz_all = normals(values["r"], values["z"])

    def displaced(index, angles):
        u, depth = tags[index]
        offset = rib_offset(piece, values, u, depth, angles)
        if not numpy.isfinite(u):
            return offset, numpy.zeros_like(offset)
        nr, nz = float(numpy.interp(u, values["u"], nr_all)), float(numpy.interp(u, values["u"], nz_all))
        length = max(math.hypot(nr, nz), 1e-12)
        return offset * nr / length, offset * nz / length

    return displaced
