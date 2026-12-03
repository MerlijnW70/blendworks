import math

import numpy

from .glass_blowing import MOST_STEPS, blow
from .glass_data import glass_type
from .glass_heat import chilled, reheated, viscosity
from .glass_ribs import levelled
from .glass_wall import arrays, parison, refined, segment_volumes, stored, thickness_from_volumes
from .limits_glass import LEAST_SIZE

STATIONS = 96
PIPE_RADIUS = 0.011
PIPE_SOURCE = "estimate: a blowpipe about 22 mm across at its gathering end"
FIRST_BUBBLE = 0.35
GLORY_HOLE = 1150.0
GLORY_HOLE_SOURCE = "estimate: glory holes run at about 1100-1200 C, the gob temperature range 1050-1200 C (en.wikipedia.org/wiki/Glass_production)"
GLORY_HOLE_TAPER = 0.15
MARVER_END = 0.25
MARVER_SOURCE = "process: the gather end is rolled and pressed on the marver, chilling the far end and the sides so the bubble does not blow out at the end"


def gathered(glass, mass_g, temperature, marver_seconds):
    volume = mass_g / 1000.0 / glass_type(glass)["density"]
    outer = (volume / (4.0 / 3.0 * math.pi * (1.0 - FIRST_BUBBLE ** 3))) ** (1.0 / 3.0)
    values = parison(outer, outer * FIRST_BUBBLE, PIPE_RADIUS, 0.0, STATIONS, temperature)
    values["T"] = chilled(glass, values["T"], values["t"], marver_seconds, marvered_share(values))
    return values


def marvered_share(values):
    reach = numpy.asarray(values["u"]) / max(float(values["u"][-1]), 1e-9)
    return numpy.clip((MARVER_END - reach) / (2.0 * GLORY_HOLE_TAPER) + 0.5, 0.0, 1.0)


def new_piece(glass, values, location, seed):
    return {"glass": glass, "wall": stored(values), "open": False, "location": list(location), "seed": seed,
            "births": [], "canes": [], "seeds": [], "history": ["gather"]}


def glory_share(values, depth):
    reach = numpy.asarray(values["u"]) / max(float(values["u"][-1]), 1e-9)
    return numpy.clip((depth - reach) / GLORY_HOLE_TAPER + 0.5, 0.0, 1.0)


def reheat(piece, seconds, depth, furnace=GLORY_HOLE):
    if seconds <= 0.0:
        return piece
    before = arrays(piece["wall"])
    values = arrays(piece["wall"])
    values["T"] = reheated(piece["glass"], values["T"], values["t"], seconds, furnace, glory_share(values, depth))
    piece["wall"] = stored(values)
    return levelled(piece, before, seconds)


def blown(piece, pressure, until, seconds, swing=0.0):
    before = arrays(piece["wall"])
    values, report = blow(piece["glass"], before, pressure, until, seconds, held=not piece["open"], swing=swing)
    finite = all(numpy.isfinite(values[key]).all() for key in ("r", "z", "t", "T"))
    torn = report["steps"] >= MOST_STEPS or not finite or float(values["t"].min()) < LEAST_SIZE
    if torn:
        raise ValueError(f"the bubble necked and tore after {report['seconds']} s: the glass is too soft for this pressure and swing; "
                         "let it cool (marver longer, lower temperature) or swing less")
    piece["wall"] = stored(refined(values))
    piece = levelled(piece, before, report["seconds"])
    piece["history"].append("blow")
    return piece, report


def cracked_off(values, share):
    u = values["u"]
    end = u[0] + (u[-1] - u[0]) * share
    keep = u < end - 1e-9
    tail = {key: numpy.interp(end, u, values[key]) for key in values}
    return {key: numpy.append(values[key][keep], tail[key]) for key in values}


def opening_weight(glass, values, start):
    u = values["u"]
    span = (u - u[0]) / max(u[-1] - u[0], 1e-12)
    softness = numpy.where(span >= start, 1.0 / viscosity(glass, values["T"]), 0.0)
    cumulative = numpy.concatenate([[0.0], numpy.cumsum((softness[1:] + softness[:-1]) / 2.0 * numpy.diff(span))])
    return (cumulative / max(cumulative[-1], 1e-30)) ** 2


def opened(piece, crack_off, rim_diameter, start, finish):
    values = arrays(piece["wall"])
    if not piece["open"]:
        values = cracked_off(values, crack_off)
    volumes = segment_volumes(values["r"], values["z"], values["t"])
    rim = values["r"][-1]
    target = rim_diameter / 2.0
    weight = opening_weight(piece["glass"], values, start)
    scale = 1.0 + (target / max(rim, 1e-9) - 1.0) * weight
    values["r"] = values["r"] * scale
    values["t"] = thickness_from_volumes(values["r"], values["z"], volumes)
    piece["wall"] = stored(values)
    piece["open"] = True
    piece["rim"] = {"finish": finish}
    piece["history"].append("open")
    return piece, dict(rim_report(values), rim_diameter=round(2.0 * float(values["r"][-1]), 5))


LIP_REACH = 0.003
COLLAR_REACH = 0.015


def rim_report(values):
    lengths = numpy.hypot(numpy.diff(values["r"]), numpy.diff(values["z"]))
    from_rim = numpy.concatenate([numpy.cumsum(lengths[::-1])[::-1], [0.0]])
    lip = values["t"][from_rim <= LIP_REACH]
    collar = values["t"][from_rim <= COLLAR_REACH]
    return {"rim_thickness": round(float(lip.mean()), 5), "collar_thickness": round(float(collar.max()), 5),
            "collar_reach": COLLAR_REACH}
