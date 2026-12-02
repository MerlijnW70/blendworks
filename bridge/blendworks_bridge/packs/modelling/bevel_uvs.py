"""UVs a bevel merges at its new vertices, replaced by the UV the nearest face before the bevel gives there, so they do not depend on where the mesh elements sit in memory."""

FLAT = 1e-12


def corner_faces(bm, verts):
    layers = list(bm.loops.layers.uv.values())
    faces = {}
    for vert in verts:
        for face in sorted(vert.link_faces, key=lambda face: face.index):
            if face.index not in faces:
                faces[face.index] = {"corners": [(tuple(loop.vert.co), [tuple(loop[layer].uv) for layer in layers]) for loop in face.loops]}
    return {"layers": len(layers), "points": [(tuple(vert.co), sorted(face.index for face in vert.link_faces)) for vert in verts], "faces": faces}


def subtract(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def spanning(corners):
    origin = corners[0][0]
    for first in range(1, len(corners) - 1):
        for second in range(first + 1, len(corners)):
            one, two = subtract(corners[first][0], origin), subtract(corners[second][0], origin)
            if dot(one, one) * dot(two, two) - dot(one, two) ** 2 > FLAT:
                return corners[0], corners[first], corners[second]
    return None


def face_uv(corners, point, layer):
    found = spanning(corners)
    if found is None:
        return None
    (origin, uv0), (first, uv1), (second, uv2) = ((corner[0], corner[1][layer]) for corner in found)
    one, two, offset = subtract(first, origin), subtract(second, origin), subtract(point, origin)
    d11, d12, d22 = dot(one, one), dot(one, two), dot(two, two)
    d1, d2 = dot(offset, one), dot(offset, two)
    span = d11 * d22 - d12 * d12
    along_one = (d22 * d1 - d12 * d2) / span
    along_two = (d11 * d2 - d12 * d1) / span
    return tuple(uv0[axis] + along_one * (uv1[axis] - uv0[axis]) + along_two * (uv2[axis] - uv0[axis]) for axis in range(2))


def nearest_corner(point, snapshot):
    distances = [(dot(subtract(point, corner), subtract(point, corner)), index) for index, (corner, _) in enumerate(snapshot["points"])]
    return snapshot["points"][min(distances)[1]][1]


def settled_uv(point, merged, faces, snapshot, layer):
    found = sorted(uv for uv in (face_uv(snapshot["faces"][index]["corners"], point, layer) for index in faces) if uv is not None)
    if not found:
        return None
    return min(found, key=lambda uv: abs(uv[0] - merged[0]) + abs(uv[1] - merged[1]))


def settle(bm, verts, snapshot):
    layers = list(bm.loops.layers.uv.values())
    settled = 0
    for vert in sorted(verts, key=lambda vert: vert.index):
        loops = list(vert.link_loops)
        if len(loops) < 2 or not snapshot["points"]:
            continue
        point = tuple(vert.co)
        faces = nearest_corner(point, snapshot)
        for number, layer in enumerate(layers[: snapshot["layers"]]):
            merged = tuple(loops[0][layer].uv)
            if any(tuple(loop[layer].uv) != merged for loop in loops[1:]):
                continue
            uv = settled_uv(point, merged, faces, snapshot, number)
            if uv is None:
                continue
            for loop in loops:
                loop[layer].uv = uv
            settled += 1
    return settled
