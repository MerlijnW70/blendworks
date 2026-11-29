"""Wall tiles as solids on a room's inner wall faces up to a height, set out from the corners, cut around openings,
on a grout bed that shows in the joints."""

from . import interior_mesh, room_plan

BED = 0.004
TILE = 0.008
SIDE_TOLERANCE = 0.05


def subtract(rect, hole):
    """The parts of an axis-aligned rectangle (a0, u0, a1, u1) outside another, as up to four rectangles."""
    a0, u0, a1, u1 = rect
    h0, v0, h1, v1 = hole
    if h0 >= a1 or h1 <= a0 or v0 >= u1 or v1 <= u0:
        return [rect]
    pieces = []
    if u0 < v0:
        pieces.append((a0, u0, a1, v0))
    if v1 < u1:
        pieces.append((a0, v1, a1, u1))
    middle = (max(u0, v0), min(u1, v1))
    if a0 < h0:
        pieces.append((a0, middle[0], h0, middle[1]))
    if h1 < a1:
        pieces.append((h1, middle[0], a1, middle[1]))
    return [piece for piece in pieces if piece[2] - piece[0] > 1e-4 and piece[3] - piece[1] > 1e-4]


def face_openings(face_start, along, length, openings):
    holes = []
    for opening in openings:
        ox, oy = opening["centre"]
        offset = (ox - face_start[0]) * along[0] + (oy - face_start[1]) * along[1]
        across = abs(-(ox - face_start[0]) * along[1] + (oy - face_start[1]) * along[0])
        if across > opening["thickness"] / 2.0 + SIDE_TOLERANCE or offset < -opening["width"] or offset > length + opening["width"]:
            continue
        holes.append((offset - opening["width"] / 2.0, opening["sill"], offset + opening["width"] / 2.0, opening["sill"] + opening["height"]))
    return holes


def layout(clear, openings, size, joint, top, base=0.0):
    """Every tile as (face index, rectangle along and up the face) and the grout bed rectangles."""
    tiles, beds = [], []
    for index, (a, b) in enumerate(room_plan.wall_segments(clear)):
        along, length = room_plan.direction(a, b)
        holes = face_openings(a, along, length, openings)
        bed = [(0.0, base, length, top)]
        for hole in holes:
            bed = [piece for rect in bed for piece in subtract(rect, hole)]
        beds.extend((index, rect) for rect in bed)
        u = base
        while u < top - 1e-6:
            x = 0.0
            while x < length - 1e-6:
                rect = (x + joint / 2.0, u + joint / 2.0, min(x + size, length) - joint / 2.0, min(u + size, top) - joint / 2.0)
                pieces = [rect]
                for hole in holes:
                    pieces = [piece for item in pieces for piece in subtract(item, hole)]
                tiles.extend((index, piece) for piece in pieces)
                x += size
            u += size
    return tiles, beds


def solid(builder, clear, index, rect, depth0, depth1, material):
    a, b = room_plan.wall_segments(clear)[index]
    (ux, uy), _ = room_plan.direction(a, b)
    nx, ny = -uy, ux
    corners = []
    for depth in (depth0, depth1):
        for along, up in ((rect[0], rect[1]), (rect[2], rect[1]), (rect[2], rect[3]), (rect[0], rect[3])):
            corners.append((a[0] + ux * along + nx * depth, a[1] + uy * along + ny * depth, up))
    for i0, i1, i2, i3 in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        builder.face([corners[i0], corners[i1], corners[i2], corners[i3]], material)


def build(ctx, name, clear, openings, size, joint, top, materials):
    tiles, beds = layout(clear, openings, size, joint, top)
    builder = interior_mesh.Builder()
    for index, rect in beds:
        solid(builder, clear, index, rect, 0.0, BED, 1)
    for index, rect in tiles:
        solid(builder, clear, index, rect, BED, BED + TILE, 0)
    obj = builder.to_object(ctx, name, materials)
    interior_mesh.metre_uvs(obj.data)
    return obj, len(tiles)
