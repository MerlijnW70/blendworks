import numpy

from .glass_blowing import blow
from .glass_heat import chilled
from .glass_ribs import levelled
from .glass_wall import arrays, refined, stored, surfaces

CHUNK_SECONDS = 0.25
MOULD_CONDUCTANCE = 400.0
MOULD_TEMPERATURE = 300.0
SETTLED = 1e-5
OVERSHOOT = 0.001
SHORTEST_CHUNK = 0.01
REACH_SHARE = 0.75
REACH_SOURCE = "practice: the parison is swung until it reaches most of the way down the mould before it is blown into it; blowing a short parison into a deep mould stretches the far end paper-thin"
MOULD_SOURCES = {
    "mould_blowing": "process: the parison, swung long, is lowered into an open two-part mould whose rim meets the pipe end and blown until it fills it; glass that touches the mould chills and stops, the free glass keeps stretching into the corners",
    "mould_contact": "estimate: a wetted wooden or preheated iron mould near 300 C takes heat across a vapour film at about 400 W/(m2 K), half the bare steel marver",
}


def placed_mould(profile, values):
    outer, _ = surfaces(values)
    points = numpy.asarray(profile, dtype=float)
    order = numpy.argsort(points[:, 1])
    radius, height = points[order, 0], points[order, 1]
    return radius, float(outer[:, 1].max()) - (height[-1] - height)


def outside_mould(points, mould_r, mould_z):
    above_top = points[:, 1] > mould_z[-1]
    limit = numpy.interp(points[:, 1], mould_z, mould_r)
    return ~above_top & ((points[:, 1] < mould_z[0]) | (points[:, 0] > limit))


def closest_on_mould(points, mould_r, mould_z):
    polyline = numpy.vstack([[0.0, mould_z[0]], numpy.stack([mould_r, mould_z], axis=1)])
    a, b = polyline[:-1], polyline[1:]
    edge = b - a
    share = numpy.clip(numpy.einsum("pkj,kj->pk", points[:, None, :] - a[None], edge) / numpy.maximum((edge ** 2).sum(axis=1), 1e-18), 0.0, 1.0)
    nearest = a[None] + share[:, :, None] * edge[None]
    distance = numpy.linalg.norm(nearest - points[:, None, :], axis=2)
    return nearest[numpy.arange(len(points)), distance.argmin(axis=1)]


def overshoot(values, mould_r, mould_z):
    outer, _ = surfaces(values)
    outside = outside_mould(outer, mould_r, mould_z)
    shift = numpy.where(outside[:, None], closest_on_mould(outer, mould_r, mould_z) - outer, 0.0)
    return shift, outside


def overshoot_size(values, mould_r, mould_z):
    shift, _ = overshoot(values, mould_r, mould_z)
    return float(numpy.linalg.norm(shift, axis=1).max())


def held_fast(values, before, stuck):
    for key in ("r", "z", "t"):
        values[key] = numpy.where(stuck, before[key], values[key])
    return values


def settled_on_mould(values, mould_r, mould_z):
    shift, outside = overshoot(values, mould_r, mould_z)
    values["r"] = numpy.maximum(values["r"] + shift[:, 0], 0.0)
    values["r"][0] = 0.0
    values["z"] = values["z"] + shift[:, 1]
    return outside


def mould_blown(piece, profile, pressure, seconds):
    values = arrays(piece["wall"])
    mould_r, mould_z = placed_mould(profile, values)
    if overshoot_size(values, mould_r, mould_z) > OVERSHOOT:
        outer, _ = surfaces(values)
        raise ValueError(f"the parison does not fit into the mould: it is {2.0 * float(outer[:, 0].max()):.4f} m wide and "
                         f"{float(outer[:, 1].max() - outer[:, 1].min()):.4f} m long; blow it smaller or use a wider, deeper mould")
    outer, _ = surfaces(values)
    length = float(outer[:, 1].max() - outer[:, 1].min())
    depth = float(mould_z[-1] - mould_z[0])
    if length < REACH_SHARE * depth:
        raise ValueError(f"the parison is {length:.3f} m long for a {depth:.3f} m deep mould: blown in, its far end would stretch paper-thin; "
                         f"swing it to at least {REACH_SHARE * depth:.3f} m first (glass_blow with swing and length) or use a shallower mould")
    stuck = numpy.zeros(len(values["r"]), dtype=bool)
    elapsed = 0.0
    while elapsed < seconds - 1e-9:
        values, stuck = refined_with(values, stuck)
        before = values
        values, step = bounded_blow(piece, values, pressure, min(CHUNK_SECONDS, seconds - elapsed), mould_r, mould_z, stuck)
        values = held_fast(values, before, stuck)
        stuck = stuck | settled_on_mould(values, mould_r, mould_z)
        values["T"] = chilled(piece["glass"], values["T"], values["t"], step, stuck.astype(float), MOULD_CONDUCTANCE, MOULD_TEMPERATURE)
        piece["wall"] = stored(values)
        piece = levelled(piece, before, step)
        pressed_inside(piece, values, stuck.astype(float))
        elapsed += step
        if stuck.all() or float(numpy.abs(values["r"] - before["r"]).max()) < SETTLED:
            break
    values, stuck = refined_with(values, stuck)
    piece["wall"] = stored(values)
    piece["history"].append("mould")
    outer, _ = surfaces(values)
    return piece, {"seconds": round(elapsed, 3), "contact_share": round(float(stuck.mean()), 3), "wall_mm": wall_report(values),
                   "height": round(float(outer[:, 1].max() - outer[:, 1].min()), 5), "diameter": round(2.0 * float(outer[:, 0].max()), 5)}


def wall_report(values):
    area = numpy.hypot(numpy.diff(values["r"]), numpy.diff(values["z"])) * (values["r"][1:] + values["r"][:-1]) * numpy.pi
    thickness = (values["t"][1:] + values["t"][:-1]) / 2.0
    order = numpy.argsort(thickness)
    share = numpy.cumsum(area[order]) / max(float(area.sum()), 1e-12)
    pick = lambda quantile: round(float(thickness[order][min(int(numpy.searchsorted(share, quantile)), len(order) - 1)]) * 1000.0, 2)
    return {"thinnest_tenth": pick(0.1), "median_by_area": pick(0.5), "thickest_tenth": pick(0.9)}


def bounded_blow(piece, values, pressure, step, mould_r, mould_z, stuck):
    while True:
        frozen = {key: value.copy() for key, value in values.items()}
        blown, _ = blow(piece["glass"], frozen, pressure, {}, step, held=not piece["open"])
        if overshoot_size(held_fast(blown, values, stuck), mould_r, mould_z) <= OVERSHOOT or step <= SHORTEST_CHUNK:
            return blown, step
        step /= 2.0


def refined_with(values, stuck):
    finer = refined(values)
    if len(finer["u"]) == len(values["u"]):
        return values, stuck
    return finer, numpy.interp(finer["u"], values["u"], stuck.astype(float)) > 0.5


def pressed_inside(piece, values, contact):
    for rib in piece.get("ribs", []):
        birth_u = numpy.asarray(piece["births"][rib["birth"]]["u"])
        touched = numpy.interp(birth_u, values["u"], contact)
        previous = numpy.asarray(rib.get("inside", numpy.zeros(len(birth_u))))
        rib["inside"] = [round(float(value), 6) for value in numpy.maximum(previous, touched)]
