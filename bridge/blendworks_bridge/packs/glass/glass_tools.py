import math

import numpy

from .glass_heat import chilled
from .glass_wall import arrays, segment_lengths, segment_volumes, stored, surfaces, thickness_from_volumes

BLOCK_SECONDS = 3.0
JACK_SECONDS = 2.0
BLOCK_SOURCE = "process: a wet cherry-wood block, a cup turned to the form, rounds and shapes the spinning bubble; the glass rolls on the block without stretching along its length, and the steam film chills it"


def arc_lengths(values):
    return numpy.concatenate([[0.0], numpy.cumsum(segment_lengths(values["r"], values["z"]))])


def block_curve(form, size, length):
    s = numpy.linspace(0.0, length, 400)
    if form == "cone":
        angle = math.radians(size)
        return s * math.sin(angle), s * math.cos(angle), s
    radius = size
    angle = numpy.minimum(s / radius, math.pi * 0.95)
    return radius * numpy.sin(angle), radius * (1.0 - numpy.cos(angle)), s


def blocked(piece, form, size, reach):
    values = arrays(piece["wall"])
    volumes = segment_volumes(values["r"], values["z"], values["t"])
    along = arc_lengths(values)
    limit = along[-1] * reach
    r_curve, z_curve, s_curve = block_curve(form, size, along[-1])
    inside = along <= limit
    bottom = float(values["z"][0])
    new_r = numpy.interp(along, s_curve, r_curve)
    new_z = bottom + numpy.interp(along, s_curve, z_curve)
    if not inside.all():
        first = int(numpy.argmin(inside))
        shift_r, shift_z = new_r[first - 1] - values["r"][first - 1], new_z[first - 1] - values["z"][first - 1]
        new_r[~inside] = values["r"][~inside] + shift_r
        new_z[~inside] = values["z"][~inside] + shift_z
    values["r"], values["z"] = numpy.maximum(new_r, 0.0), new_z
    values["r"][0] = 0.0
    values["t"] = thickness_from_volumes(values["r"], values["z"], volumes)
    values["T"] = chilled(piece["glass"], values["T"], values["t"], BLOCK_SECONDS, inside.astype(float))
    piece["wall"] = stored(values)
    piece["history"].append("block")
    return piece, {"form": form, "height": round(float(values["z"][-1] - values["z"][0]), 5), "rim_diameter": round(2.0 * float(values["r"][-1]), 5)}


def jacked(piece, at, diameter, width):
    values = arrays(piece["wall"])
    volumes = segment_volumes(values["r"], values["z"], values["t"])
    along = arc_lengths(values) / max(float(arc_lengths(values)[-1]), 1e-12)
    centre_r = float(numpy.interp(at, along, values["r"]))
    target = diameter / 2.0
    weight = numpy.exp(-0.5 * ((along - at) / max(width, 1e-4)) ** 2)
    values["r"] = values["r"] * (1.0 + (target / max(centre_r, 1e-9) - 1.0) * weight)
    values["t"] = thickness_from_volumes(values["r"], values["z"], volumes)
    values["T"] = chilled(piece["glass"], values["T"], values["t"], JACK_SECONDS, weight)
    piece["wall"] = stored(values)
    piece["history"].append("jacks")
    return piece, {"diameter": round(2.0 * float(numpy.interp(at, along, values["r"])), 5)}


PADDLE_SECONDS = 2.0
PADDLE_EDGE = 2.0
PADDLE_EDGE_SOURCE = "process: the paddle flattens the base but the hot glass rolls round its edge, leaving a bend about twice the wall thickness across"
PADDLE_SOURCE = "process: a wet wooden paddle pressed against the far end of the spinning piece flattens its base so it stands; the steam film chills the base"


def paddle_plane(values, flat):
    outer, _ = surfaces(values)
    edge = int(numpy.argmax(outer[:, 0] >= flat))
    if edge < 2:
        raise ValueError(f"the base is narrower than the paddle's flat of {2.0 * flat} m; blow the piece wider first")
    a, b = outer[edge - 1], outer[edge]
    share = (flat - a[0]) / max(b[0] - a[0], 1e-12)
    return a[1] + (b[1] - a[1]) * share, edge


def paddled(piece, diameter):
    values = arrays(piece["wall"])
    volumes = segment_volumes(values["r"], values["z"], values["t"])
    flat = diameter / 2.0
    plane, edge = paddle_plane(values, flat)
    bend = PADDLE_EDGE * float(values["t"][edge])
    share = numpy.clip((flat - values["r"]) / max(bend, 1e-9), 0.0, 1.0)
    share = share * share * (3.0 - 2.0 * share)
    pressed = numpy.arange(len(values["r"])) < edge
    for _ in range(3):
        flattened = plane + values["t"] / 2.0
        values["z"] = numpy.where(pressed, share * flattened + (1.0 - share) * numpy.maximum(values["z"], flattened), values["z"])
        values["t"] = thickness_from_volumes(values["r"], values["z"], volumes)
    values["T"] = chilled(piece["glass"], values["T"], values["t"], PADDLE_SECONDS, pressed.astype(float))
    piece["wall"] = stored(values)
    piece["history"].append("paddle")
    return piece, {"base_diameter": round(2.0 * flat, 5), "base_thickness": round(float(values["t"][0]), 5)}
