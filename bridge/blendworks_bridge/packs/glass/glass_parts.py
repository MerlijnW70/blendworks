import math

import numpy

from .glass_data import glass_type
from .glass_drawing import drawing_heat, drawn, gob_cylinder
from .glass_wall import arrays, surfaces

PROFILE_STEP = 0.0003
JOIN_SHARE = 0.25
JOIN_SOURCE = "estimate: a drawn stem flows into the bowl base over about a quarter of its radius, rounded by surface tension"


def volume_of(glass, mass_g):
    return mass_g / 1000.0 / glass_type(glass)["density"]


def joint_z(piece):
    if piece.get("solid"):
        return float(piece["solid"]["z"][-1])
    outer, _ = surfaces(arrays(piece["wall"]))
    return float(outer[0, 1])


def pulled(piece, mass_g, length, hot, cold, seconds):
    volume = volume_of(piece["glass"], mass_g)
    start_length = max(2.0 * (volume / math.pi) ** (1.0 / 3.0), 1e-3)
    if start_length >= length:
        start_length = length * 0.5
    stem = drawn(piece["glass"], volume, start_length, length, drawing_heat(hot, cold), seconds)
    top = joint_z(piece)
    along = numpy.asarray(stem["along"])
    along = along * (length / max(along[-1] + (along[-1] - along[-2]) / 2.0, 1e-9))
    z = numpy.concatenate([[top], top - along, [top - length]])
    radius = numpy.asarray(stem["radius"])
    r = numpy.concatenate([[radius[0]], radius, [radius[-1]]])
    profile = {"r": r.tolist(), "z": z.tolist()}
    piece["solid"] = joined(piece.get("solid"), profile)
    piece["history"].append("pull")
    return piece, {"length": length, "least_diameter": round(2.0 * float(radius.min()), 5), "greatest_diameter": round(2.0 * float(radius.max()), 5)}


def joined(old, new):
    if not old:
        return new
    return {"r": list(old["r"]) + list(new["r"][1:]), "z": list(old["z"]) + list(new["z"][1:])}


def resampled(solid):
    z = numpy.asarray(solid["z"])
    r = numpy.asarray(solid["r"])
    count = max(int(math.ceil((z[0] - z[-1]) / PROFILE_STEP)), 8)
    fine = numpy.linspace(z[0], z[-1], count)
    return fine, numpy.interp(-fine, -z, r)


def swelling(z, centre, radius, height):
    share = 1.0 - ((z - centre) / max(height, 1e-9)) ** 2
    return radius * numpy.sqrt(numpy.clip(share, 0.0, 1.0))


def added_volume(z, r, centre, radius, height):
    swell = numpy.maximum(swelling(z, centre, radius, height), r)
    return float(numpy.sum(math.pi * (swell ** 2 - r ** 2)) * abs(z[1] - z[0]))


def knopped(piece, mass_g, at, flatness):
    if not piece.get("solid"):
        raise ValueError("pull a stem before applying a knop or merese to it")
    z, r = resampled(piece["solid"])
    centre = z[0] + (z[-1] - z[0]) * at
    volume = volume_of(piece["glass"], mass_g)
    low, high = 1e-4, 0.1
    for _ in range(60):
        radius = (low + high) / 2.0
        if added_volume(z, r, centre, radius, radius * (1.0 - flatness)) < volume:
            low = radius
        else:
            high = radius
    radius = (low + high) / 2.0
    r = numpy.maximum(r, swelling(z, centre, radius, radius * (1.0 - flatness)))
    piece["solid"] = {"r": r.tolist(), "z": z.tolist()}
    piece["history"].append("knop")
    return piece, {"diameter": round(2.0 * radius, 5), "height": round(2.0 * radius * (1.0 - flatness), 5)}


def footed(piece, mass_g, diameter, rise, fold):
    volume = volume_of(piece["glass"], mass_g)
    radius = diameter / 2.0
    thickness = volume / (math.pi * radius ** 2 + 2.0 * math.pi * (radius - fold / 2.0) * fold)
    piece["foot"] = {"radius": radius, "thickness": thickness, "rise": rise, "fold": fold}
    piece["history"].append("foot")
    return piece, {"diameter": diameter, "thickness": round(thickness, 5), "fold": fold}


def baluster_radius(share, radius, inverted):
    x = 1.0 - share if inverted else share
    return radius * numpy.sin(math.pi * numpy.clip(x, 0.0, 1.0) ** 0.75) ** 0.8


def balustered(piece, mass_g, at, length, diameter, inverted):
    if not piece.get("solid"):
        raise ValueError("pull a stem before blowing a baluster into it")
    z, r = resampled(piece["solid"])
    top = z[0] + (z[-1] - z[0]) * at
    share = (top - z) / length
    inside = (share >= 0.0) & (share <= 1.0)
    outer = numpy.where(inside, baluster_radius(share, diameter / 2.0, inverted), 0.0)
    volume = volume_of(piece["glass"], mass_g)
    step = abs(z[1] - z[0])
    shell = float(numpy.sum(math.pi * outer ** 2) * step)
    if volume >= shell:
        raise ValueError(f"{mass_g} g fills a {diameter * 1000:.0f} mm baluster solid; use less glass or a wider baluster")
    low, high = 0.0, diameter / 2.0
    for _ in range(60):
        wall = (low + high) / 2.0
        hollow = numpy.maximum(outer - wall, 0.0)
        if float(numpy.sum(math.pi * (outer ** 2 - hollow ** 2)) * step) < volume:
            low = wall
        else:
            high = wall
    wall = (low + high) / 2.0
    hollow = numpy.maximum(outer - wall, 0.0)
    r = numpy.where(inside, numpy.maximum(r, outer), r)
    piece["solid"] = {"r": r.tolist(), "z": z.tolist()}
    keep = hollow > 1e-5
    if keep.any():
        piece.setdefault("voids", []).append({"r": hollow[keep].tolist(), "z": z[keep].tolist()})
    piece["history"].append("baluster")
    return piece, {"diameter": diameter, "wall": round(wall, 5), "length": length}


def winged(piece, at, length, reach, loops, cane_diameter, crests, count, oxide, share):
    if not piece.get("solid"):
        raise ValueError("pull a stem before winding wings on it")
    z = numpy.asarray(piece["solid"]["z"])
    top = float(z[0] + (z[-1] - z[0]) * at)
    piece.setdefault("wings", []).append({"top": top, "height": length, "reach": reach, "loops": loops, "radius": cane_diameter / 2.0,
                                          "crests": crests, "crest_share": 1.0, "count": count, "phase": 0.0,
                                          "oxide": oxide, "share": share})
    piece["history"].append("wings")
    return piece, {"wings": count, "top": round(top, 5), "height": length}
