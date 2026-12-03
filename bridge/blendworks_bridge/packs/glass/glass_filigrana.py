import math

import numpy

from .glass_canes import TRAPPED_AIR_SHARE, birth_record, crossing_cells
from .glass_heat import viscosity
from .glass_wall import arrays, stored

KINDS = ("a_fili", "a_retorti")
LAYERS = ("outer", "inner")
SKIN = 0.04
RETORTI_REACH = 0.7


def threads_of(kind, threads, thread_diameter):
    if kind == "a_fili":
        return [{"rho": 0.0, "phi": 0.0, "radius": thread_diameter / 2.0}]
    return [{"rho": RETORTI_REACH, "phi": 2.0 * math.pi * index / threads, "radius": thread_diameter / 2.0} for index in range(threads)]


def band_for(piece, layer, depth_share):
    bands = [item["band"] for item in piece["canes"]]
    if layer == "outer" or not bands:
        if layer == "inner":
            return [-1.0 + SKIN, -1.0 + SKIN + depth_share]
        top = min([band[0] for band in bands], default=1.0 - SKIN)
        return [top - depth_share, top]
    top = min(band[0] for band in bands)
    return [top - depth_share, top]


def picked_up(piece, kind, count, cane_diameter, threads, thread_diameter, pitch, twist, layer, phase):
    values = arrays(piece["wall"])
    depth_share = min(2.0 * cane_diameter / float(numpy.median(values["t"])), 1.0)
    band = band_for(piece, layer, depth_share)
    if band[0] < -1.0 or band[1] > 1.0:
        raise ValueError(f"the wall is {float(numpy.median(values['t'])) * 1000:.1f} mm thick; no room for another layer of {cane_diameter * 1000:.1f} mm canes")
    piece["births"].append(birth_record(values))
    birth = len(piece["births"]) - 1
    entry = {"kind": kind, "count": count, "band": band, "threads": threads_of(kind, threads, thread_diameter), "pitch": pitch,
             "twist": twist, "phase": phase, "fill": 0.8, "u_range": [float(values["u"][0]), float(values["u"][-1])], "birth": birth}
    trapped = trapped_air(piece, entry, thread_diameter)
    piece["canes"].append(entry)
    piece["seeds"].extend(trapped)
    piece["history"].append("cane")
    return piece, {"layer": layer, "band": [round(value, 4) for value in band], "trapped_air": len(trapped)}


def trapped_air(piece, entry, thread_diameter):
    births = piece["births"]
    found = []
    for other in piece["canes"]:
        outer, inner = (other, entry) if other["band"][0] >= entry["band"][1] - 1e-9 else (entry, other)
        resolved = [dict(layer, birth=births[layer["birth"]]) for layer in (outer, inner)]
        depth = (outer["band"][0] + inner["band"][1]) / 2.0
        for u, theta in crossing_cells(*resolved):
            found.append({"u": u, "theta": theta, "depth": depth, "radius": TRAPPED_AIR_SHARE * thread_diameter / 2.0, "birth": entry["birth"]})
    return found


def twist_weight(glass, values):
    softness = 1.0 / viscosity(glass, values["T"])
    u = values["u"]
    cumulative = numpy.concatenate([[0.0], numpy.cumsum((softness[1:] + softness[:-1]) / 2.0 * numpy.diff(u))])
    return 1.0 - cumulative / max(cumulative[-1], 1e-30)


def twisted(piece, turns):
    values = arrays(piece["wall"])
    weight = twist_weight(piece["glass"], values)
    values["twist"] = values["twist"] + turns * weight
    piece["wall"] = stored(values)
    piece["history"].append("twist")
    return piece, {"turns": turns, "pole_turns": round(float(turns * weight[0]), 4)}
