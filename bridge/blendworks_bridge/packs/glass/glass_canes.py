import math

import numpy

from .glass_wall import frames_at, normals, segment_lengths

INSIDE_SHARE = 0.9
SAMPLES_PER_TURN = 48
LEAST_SAMPLES = 96
MOST_SAMPLES = 900
TRAPPED_AIR_SHARE = 0.6
TRAPPED_AIR_SOURCE = "estimate: air trapped where two twisted cane layers cross fills about the gap between round threads, a seed about 0.6 thread radii across before blowing"
POLE_RADIUS = 1e-4
LATTIMO_VISCOSITY_RATIO = 3.0
INCLUSION_SOURCE = ("G. I. Taylor, The viscosity of a fluid containing small drops of another fluid, Proc. R. Soc. A 138 (1932) 41: a drop of viscosity "
                    "ratio m strains 5/(2+3m) times the surrounding flow; lattimo opal glass full of SnO2 crystals is estimated three times stiffer than cristallo")


def arc_along(values):
    return numpy.concatenate([[0.0], numpy.cumsum(segment_lengths(values["r"], values["z"]))])


def birth_record(values):
    du = numpy.gradient(values["u"])
    ds = numpy.gradient(arc_along(values)) / numpy.maximum(du, 1e-12)
    return {"u": values["u"].tolist(), "ds": ds.tolist(), "r": values["r"].tolist(), "t": values["t"].tolist(),
            "twist": values["twist"].tolist(), "s": arc_along(values).tolist()}


def inclusion_share(viscosity_ratio):
    return 5.0 / (2.0 + 3.0 * viscosity_ratio)


def stretches(values, birth, u, viscosity_ratio=1.0):
    now = birth_record(values)
    def at(record, key):
        return numpy.interp(u, record["u"], record[key])
    along = at(now, "ds") / numpy.maximum(at(birth, "ds"), 1e-12)
    hoop = numpy.where(at(birth, "r") > POLE_RADIUS, at(now, "r") / numpy.maximum(at(birth, "r"), POLE_RADIUS), numpy.sqrt(along))
    depth = at(now, "t") / numpy.maximum(at(birth, "t"), 1e-12)
    share = inclusion_share(viscosity_ratio)
    return along ** share, hoop ** share, depth ** share


def wall_position(values, u, theta, depth):
    point, nr, nz = frames_at(values, u)
    reach = point["r"] + nr * depth * point["t"] / 2.0
    height = point["z"] + nz * depth * point["t"] / 2.0
    return numpy.stack([reach * numpy.cos(theta), reach * numpy.sin(theta), height], axis=1), point


def kept_inside(depth, half_axis, thickness):
    room = numpy.maximum(INSIDE_SHARE - 2.0 * half_axis / numpy.maximum(thickness, 1e-12), 0.0)
    return numpy.clip(depth, -room, room)


def thread_samples(values, layer):
    low, high = layer["u_range"]
    high = min(high, float(values["u"][-1]))
    twist_turns = abs(float(numpy.interp(high, values["u"], values["twist"]) - numpy.interp(low, values["u"], values["twist"]))) + abs(layer.get("twist", 0.0))
    pitch_turns = layer.get("pitch", 0.0) * float(numpy.interp(high, layer["birth"]["u"], layer["birth"]["s"]))
    count = int(numpy.clip((twist_turns + pitch_turns) * SAMPLES_PER_TURN, LEAST_SAMPLES, MOST_SAMPLES))
    return numpy.linspace(low, high, count)


def thread_paths(values, layer):
    u = thread_samples(values, layer)
    birth = layer["birth"]
    along, hoop, depth_stretch = stretches(values, birth, u, layer.get("viscosity_ratio", LATTIMO_VISCOSITY_RATIO))
    turned = numpy.interp(u, values["u"], values["twist"]) - numpy.interp(u, birth["u"], birth["twist"])
    s_birth = numpy.interp(u, birth["u"], birth["s"]) / max(birth["s"][-1], 1e-12)
    pre_twist = layer.get("twist", 0.0) * s_birth
    cane_s = numpy.interp(u, birth["u"], birth["s"])
    count = layer["count"]
    spacing = 2.0 * math.pi / count
    low_band, high_band = layer["band"]
    paths = []
    for cane in range(count):
        base = layer.get("phase", 0.0) + cane * spacing + 2.0 * math.pi * (turned + pre_twist)
        for thread in layer["threads"]:
            phi = thread["phi"] + 2.0 * math.pi * layer.get("pitch", 0.0) * cane_s
            lateral = thread["rho"] * numpy.cos(phi) * spacing / 2.0 * layer.get("fill", 0.8)
            depth = (low_band + high_band) / 2.0 + thread["rho"] * numpy.sin(phi) * (high_band - low_band) / 2.0
            radius = thread["radius"]
            half_depth = radius * depth_stretch
            point = frames_at(values, u)[0]
            depth = kept_inside(depth, half_depth, point["t"])
            centre, _ = wall_position(values, u, base + lateral, depth)
            paths.append({"centre": centre, "u": u, "depth_axis": half_depth, "width_axis": radius * hoop,
                          "theta": base + lateral, "depth": depth})
    return paths


def unit_rows(vectors):
    return vectors / numpy.maximum(numpy.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)


def wall_normals_3d(values, u, theta):
    nr_all, nz_all = normals(values["r"], values["z"])
    nr = numpy.interp(u, values["u"], nr_all)
    nz = numpy.interp(u, values["u"], nz_all)
    return unit_rows(numpy.stack([nr * numpy.cos(theta), nr * numpy.sin(theta), nz], axis=1))


def crossing_cells(outer, inner):
    gap = outer.get("twist", 0.0) - inner.get("twist", 0.0)
    if outer["count"] != inner["count"] or abs(gap) < 1e-9 or outer.get("twist", 0.0) * inner.get("twist", 0.0) > 0.0:
        return []
    count = outer["count"]
    spacing = 2.0 * math.pi / count
    birth = inner["birth"]
    arc = numpy.asarray(birth["s"]) / max(birth["s"][-1], 1e-12)
    low, high = max(outer["u_range"][0], inner["u_range"][0]), min(outer["u_range"][1], inner["u_range"][1])
    phase = inner.get("phase", 0.0) - outer.get("phase", 0.0)
    cells = []
    rows = int(math.ceil(abs(gap) * count)) + 1
    for row in range(-rows, rows + 1):
        share = (phase + row * spacing) / (2.0 * math.pi * gap)
        u = float(numpy.interp(share, arc, birth["u"]))
        if not 0.0 < share < 1.0 or not low < u < high:
            continue
        for cane in range(count):
            theta = outer.get("phase", 0.0) + (cane + 0.5) * spacing + 2.0 * math.pi * outer.get("twist", 0.0) * share
            cells.append((u, theta))
    return cells
