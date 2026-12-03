import math

import numpy

from .glass_cutters import swept_wheel
from .glass_wall import arrays, depth_surface, normals

PATTERNS = ("flutes", "diamonds", "star", "flats")
PROFILES = ("mitre", "flat")


def outer_profile(piece):
    values = arrays(piece["wall"])
    outer, u = depth_surface(values, 1.0)
    nr, nz = normals(values["r"], values["z"])
    return outer, numpy.interp(u, values["u"], nr), numpy.interp(u, values["u"], nz)


def side_point(piece, height_share, angle):
    outer, nr, nz = outer_profile(piece)
    side = outer[:, 0] > 0.25 * outer[:, 0].max()
    z_low, z_high = float(outer[side, 1].min()), float(outer[side, 1].max())
    z = z_low + (z_high - z_low) * height_share
    order = numpy.argsort(outer[side, 1])
    r = float(numpy.interp(z, outer[side, 1][order], outer[side, 0][order]))
    n_r = float(numpy.interp(z, outer[side, 1][order], nr[side][order]))
    n_z = float(numpy.interp(z, outer[side, 1][order], nz[side][order]))
    direction = numpy.array([math.cos(angle), math.sin(angle), 0.0])
    return direction * r + numpy.array([0.0, 0.0, z]), direction * n_r + numpy.array([0.0, 0.0, n_z])


def base_disc(piece):
    outer, _, _ = outer_profile(piece)
    low = float(outer[:, 1].min())
    flat = outer[outer[:, 1] < low + 0.0005]
    return low, float(flat[:, 0].max()) if len(flat) else float(outer[:, 0].max()) * 0.3


def line_cutters(cut):
    return dict(radius=cut["wheel_radius"], profile=cut["profile"], angle=cut["angle"], width=cut["width"])


def flute_cuts(piece, cut):
    cutters = []
    for k in range(cut["count"]):
        angle = 2.0 * math.pi * k / cut["count"] + math.radians(cut["phase"])
        start, start_normal = side_point(piece, cut["from"], angle)
        end, end_normal = side_point(piece, cut["to"], angle)
        cutters.append(swept_wheel(start, end, start_normal + end_normal, cut["depth"], **line_cutters(cut)))
    return cutters


def diamond_cuts(piece, cut):
    cutters = []
    turn = 2.0 * math.pi / cut["count"] * cut["slope"]
    for sign in (1.0, -1.0):
        for k in range(cut["count"]):
            angle = 2.0 * math.pi * k / cut["count"] + math.radians(cut["phase"])
            start, start_normal = side_point(piece, cut["from"], angle)
            end, end_normal = side_point(piece, cut["to"], angle + sign * turn)
            cutters.append(swept_wheel(start, end, start_normal + end_normal, cut["depth"], **line_cutters(cut)))
    return cutters


def star_cuts(piece, cut):
    low, radius = base_disc(piece)
    reach = radius * cut["to"]
    cutters = []
    for k in range(cut["count"]):
        angle = math.pi * k / cut["count"] + math.radians(cut["phase"])
        direction = numpy.array([math.cos(angle), math.sin(angle), 0.0])
        start = -direction * reach + numpy.array([0.0, 0.0, low])
        end = direction * reach + numpy.array([0.0, 0.0, low])
        cutters.append(swept_wheel(start, end, [0.0, 0.0, -1.0], cut["depth"], **line_cutters(cut)))
    return cutters


def flat_cuts(piece, cut):
    cut = dict(cut, profile="flat")
    return flute_cuts(piece, cut)


def thinnest_wall(piece, low, high):
    values = arrays(piece["wall"])
    z = values["z"]
    side = values["r"] > 0.25 * values["r"].max()
    z_low, z_high = float(z[side].min()), float(z[side].max())
    band = side & (z >= z_low + (z_high - z_low) * low) & (z <= z_low + (z_high - z_low) * high)
    return float(values["t"][band].min()) if band.any() else float(values["t"].min())


def cutters_for(piece, cut):
    pattern = {"flutes": flute_cuts, "diamonds": diamond_cuts, "star": star_cuts, "flats": flat_cuts}[cut["pattern"]]
    return pattern(piece, cut)


CUT_SHARE = 0.6
CUT_SHARE_SOURCE = "practice: cutters leave at least about 40 % of the wall under the deepest cut; deeper the piece cracks on the wheel"


def recorded(piece, cut):
    if cut["pattern"] != "star":
        wall = thinnest_wall(piece, cut["from"], cut["to"])
        if cut["depth"] > CUT_SHARE * wall:
            raise ValueError(f"a {cut['depth']} m cut is too deep for a wall {wall:.4f} m thick here; cut at most {CUT_SHARE * wall:.4f} m or blow the blank thicker")
    piece.setdefault("cuts", []).append(cut)
    piece["history"].append(f"cut_{cut['pattern']}")
    return piece


def polished(piece, how):
    for cut in piece.get("cuts", []):
        cut["polish"] = how
    piece["history"].append(f"polish_{how}")
    return piece
