import math


def _normalize(vector):
    x, y, z = float(vector[0]), float(vector[1]), float(vector[2])
    length = math.sqrt(x * x + y * y + z * z)
    if length == 0.0:
        return (0.0, 0.0, 1.0)
    return (x / length, y / length, z / length)


def slope_degrees_from_normal(normal):
    _, _, z = _normalize(normal)
    clamped = min(1.0, max(0.0, abs(z)))
    return math.degrees(math.acos(clamped))


def aligned_up_vector(normal, mode, factor):
    if mode == "up":
        return (0.0, 0.0, 1.0)
    ux, uy, uz = _normalize(normal)
    if mode == "normal":
        return (ux, uy, uz)
    f = float(factor)
    return _normalize((f * ux, f * uy, (1.0 - f) + f * uz))


def filter_root_objects(names_list, parent_map):
    unique = list(dict.fromkeys(names_list))
    group = set(unique)
    roots = []
    for name in unique:
        ancestor = parent_map.get(name)
        seen = {name}
        has_grouped_ancestor = False
        while ancestor is not None and ancestor not in seen:
            if ancestor in group:
                has_grouped_ancestor = True
                break
            seen.add(ancestor)
            ancestor = parent_map.get(ancestor)
        if not has_grouped_ancestor:
            roots.append(name)
    return roots


def compute_group_translation(origin_xyz, hit_xyz, embed, bottom_z=None):
    dx = float(hit_xyz[0]) - float(origin_xyz[0])
    dy = float(hit_xyz[1]) - float(origin_xyz[1])
    ref_z = float(origin_xyz[2]) if bottom_z is None else float(bottom_z)
    dz = (float(hit_xyz[2]) - float(embed)) - ref_z
    return [dx, dy, dz]
