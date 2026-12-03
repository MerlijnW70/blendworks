import numpy

from .glass_data import glass_type
from .glass_wall import arrays, curvatures, depth_surface, glass_volume, normals, stored

INSET = 0.02
CASING_SOURCE = "process: a colour layer is cased over the gather by dipping it into a pot of coloured glass (outer casing) or by gathering clear over a first coloured gather (inner casing); either way the first bubble stays as blown and the gather grows outward; blowing thins every layer in step, so each keeps its share of the wall"
SIDES = ("outer", "inner")


def remapped(band, share, side):
    if side == "outer":
        return [-1.0 + (value + 1.0) * (1.0 - share) for value in band]
    return [1.0 - (1.0 - value) * (1.0 - share) for value in band]


def grown_thickness(values, share):
    _, hoop = curvatures(values["r"], values["z"])
    radius = numpy.maximum(1.0 / numpy.maximum(numpy.abs(hoop), 1e-6), values["t"] / 2.0)
    inner = radius - values["t"] / 2.0
    outer = radius + values["t"] / 2.0
    shell = outer ** 3 - inner ** 3
    return (outer ** 3 + share / (1.0 - share) * shell) ** (1.0 / 3.0) - inner


def cased(piece, side, mass_g, temperature, oxides, opacifier, volume_share):
    values = arrays(piece["wall"])
    density = glass_type(piece["glass"])["density"]
    present = glass_volume(values) * density * 1000.0
    share = mass_g / (mass_g + present)
    grown = grown_thickness(values, share)
    nr, nz = normals(values["r"], values["z"])
    shift = (grown - values["t"]) / 2.0
    values["r"] = numpy.maximum(values["r"] + nr * shift, 0.0)
    values["r"][0] = 0.0
    values["z"] = values["z"] + nz * shift
    values["t"] = grown
    values["T"] = (1.0 - share) * values["T"] + share * temperature
    for group in ("canes", "layers"):
        for item in piece.get(group, []):
            item["band"] = remapped(item["band"], share, side)
    for seed in piece.get("seeds", []):
        seed["depth"] = remapped([seed["depth"]], share, side)[0]
    band = [1.0 - 2.0 * share, 1.0] if side == "outer" else [-1.0, -1.0 + 2.0 * share]
    if oxides or opacifier != "none":
        layer = {"band": band, "oxides": dict(oxides), "opacifier": opacifier, "volume_share": volume_share, "side": side}
        piece.setdefault("layers", []).append(layer)
    piece["wall"] = stored(values)
    piece["history"].append("case")
    return piece, {"layers": len(piece.get("layers", [])), "share": round(share, 4), "band": [round(value, 4) for value in band],
                   "wall_thickness": round(float(numpy.median(values["t"])), 5)}


def layer_outline(values, band):
    low, high = max(band[0], -1.0 + INSET), min(band[1], 1.0 - INSET)
    upper, upper_u = depth_surface(values, high)
    lower, lower_u = depth_surface(values, low)
    points = numpy.vstack([upper, lower[::-1]])
    u = numpy.concatenate([upper_u, lower_u[::-1]])
    depth = numpy.concatenate([numpy.full(len(upper), high), numpy.full(len(lower), low)])
    points[0, 0] = points[-1, 0] = 0.0
    return points, numpy.stack([u, depth], axis=1)
