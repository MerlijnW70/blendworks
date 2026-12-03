import math

import numpy

from .glass_wall import arrays, depth_surface, normals

CAP_POINTS = 9
FOLD_POINTS = 9


def arc(centre, radius, start, end, count):
    angles = numpy.linspace(start, end, count)
    return numpy.stack([centre[0] + radius * numpy.cos(angles), centre[1] + radius * numpy.sin(angles)], axis=1)


def rim_cap(values, rounded):
    nr, nz = normals(values["r"], values["z"])
    centre = numpy.array([values["r"][-1], values["z"][-1]])
    half = values["t"][-1] / 2.0
    normal = math.atan2(nz[-1], nr[-1])
    if not rounded:
        return numpy.array([centre - half * numpy.array([nr[-1], nz[-1]]), centre + half * numpy.array([nr[-1], nz[-1]])])
    return arc(centre, half, normal + math.pi, normal, CAP_POINTS)


def outer_down_to(outer, u, radius):
    keep = outer[:, 0] >= radius
    if radius <= 0.0 or keep.all():
        return outer[::-1], u[::-1]
    first = int(numpy.argmax(keep))
    a, b = outer[first - 1], outer[first]
    share = (radius - a[0]) / max(b[0] - a[0], 1e-12)
    joint = a + (b - a) * share
    joint_u = u[first - 1] + (u[first] - u[first - 1]) * share
    return numpy.vstack([outer[first:][::-1], joint[None, :]]), numpy.append(u[first:][::-1], joint_u)


def plain_tags(count):
    return numpy.full((count, 2), [numpy.nan, 0.0])


def wall_tags(u, depth):
    return numpy.stack([numpy.asarray(u, dtype=float), numpy.broadcast_to(depth, numpy.shape(u)).astype(float)], axis=1)


def foot_outline(foot, top_radius, top_z):
    radius, t, rise, fold = foot["radius"], foot["thickness"], foot["rise"], foot["fold"]
    edge_mid = top_z - t / 2.0 - rise
    points = [[top_radius, top_z], [radius - t / 2.0, edge_mid + t / 2.0]]
    if fold > 0.0:
        bend = arc((radius - t / 2.0, edge_mid - t / 2.0), t, math.pi / 2.0, -math.pi / 2.0, FOLD_POINTS)
        points += bend[1:].tolist()
        tail = arc((radius - fold, edge_mid - t), t / 2.0, -math.pi / 2.0, -3.0 * math.pi / 2.0, FOLD_POINTS)
        points += tail.tolist()
    else:
        bend = arc((radius - t / 2.0, edge_mid), t / 2.0, math.pi / 2.0, -math.pi / 2.0, FOLD_POINTS)
        points += bend[1:].tolist()
    centre_z = top_z - t
    points.append([0.0, centre_z])
    return numpy.array(points)


def solid_profile(solid):
    return numpy.stack([numpy.asarray(solid["r"], dtype=float), numpy.asarray(solid["z"], dtype=float)], axis=1)


def outline(piece):
    points, _ = tagged_outline(piece)
    return points


def tagged_outline(piece):
    values = arrays(piece["wall"])
    outer, outer_u = depth_surface(values, 1.0)
    inner, inner_u = depth_surface(values, -1.0)
    rounded = piece.get("rim", {}).get("finish", "fire_polished") == "fire_polished" and piece.get("open", False)
    cap = rim_cap(values, rounded)[1:-1]
    parts = [(inner, wall_tags(inner_u, -1.0)), (cap, wall_tags(numpy.full(len(cap), values["u"][-1]), numpy.linspace(-1.0, 1.0, len(cap) + 2)[1:-1]))]
    solid = piece.get("solid")
    foot = piece.get("foot")
    if solid:
        profile = solid_profile(solid)
        parts.append(tagged(*outer_down_to(outer, outer_u, profile[0, 0])))
        parts.append((profile, plain_tags(len(profile))))
        if foot:
            parts.append(plain(foot_outline(foot, profile[-1, 0], profile[-1, 1])[1:]))
        else:
            parts.append(plain(numpy.array([[0.0, profile[-1, 1]]])))
    elif foot:
        parts.append(tagged(*outer_down_to(outer, outer_u, foot.get("joint_radius", 0.006))))
        parts.append(plain(foot_outline(foot, foot.get("joint_radius", 0.006), float(outer[0, 1]))[1:]))
    else:
        parts.append(tagged(outer[::-1], outer_u[::-1]))
    points = numpy.vstack([part[0] for part in parts])
    tags = numpy.vstack([part[1] for part in parts])
    return deduplicated(points, tags)


def plain(points):
    return points, plain_tags(len(points))


def tagged(points, u):
    return points, wall_tags(u, 1.0)


def deduplicated(points, tags):
    keep = [0]
    for index in range(1, len(points)):
        if numpy.hypot(*(points[index] - points[keep[-1]])) > 1e-6:
            keep.append(index)
    return axis_closed(points[keep].copy()), tags[keep]


def axis_closed(points):
    points[0, 0] = 0.0
    points[-1, 0] = 0.0
    points[:, 0] = numpy.maximum(points[:, 0], 0.0)
    return points


def closed_polygon(points):
    return numpy.vstack([points, points[:1]])


def outline_normals(points):
    closed = closed_polygon(points)
    area = 0.5 * float(numpy.sum(closed[:-1, 0] * closed[1:, 1] - closed[1:, 0] * closed[:-1, 1]))
    tangent = numpy.gradient(points, axis=0)
    tangent /= numpy.maximum(numpy.linalg.norm(tangent, axis=1, keepdims=True), 1e-12)
    inward = numpy.stack([-tangent[:, 1], tangent[:, 0]], axis=1)
    return inward if area > 0.0 else -inward


def ray_hits(origins, directions, a, b):
    edge = b - a
    cross = directions[:, None, 0] * edge[None, :, 1] - directions[:, None, 1] * edge[None, :, 0]
    offset = a[None, :, :] - origins[:, None, :]
    safe = numpy.where(numpy.abs(cross) < 1e-15, 1e-15, cross)
    along = (offset[:, :, 0] * edge[None, :, 1] - offset[:, :, 1] * edge[None, :, 0]) / safe
    share = (offset[:, :, 0] * directions[:, None, 1] - offset[:, :, 1] * directions[:, None, 0]) / safe
    valid = (numpy.abs(cross) > 1e-15) & (along > 1e-7) & (share >= 0.0) & (share <= 1.0)
    return numpy.where(valid, along, numpy.inf).min(axis=1)


def thickness_across(points):
    mirrored = points * numpy.array([-1.0, 1.0])
    full = numpy.vstack([points, mirrored[::-1]])
    closed = closed_polygon(full)
    inward = outline_normals(points)
    distance = ray_hits(points + inward * 1e-7, inward, closed[:-1], closed[1:])
    return numpy.where(numpy.isfinite(distance), distance, 0.0)
