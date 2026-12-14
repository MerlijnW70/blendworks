import bmesh
import numpy

from ....core.errors import BridgeError
from ..chip_carving.face import face_axes, flat_faces
from ..tracery.board import Board
from ..tracery.layout import box_gap, contains, gap, overlapping
from ..wood_grain import frame_of

PLAN_FACES = ("top", "bottom")


def through_openings(part):
    board = Board(part, frame_of(part))
    loops = sorted(board.slice_loops(), key=lambda loop: -abs(float(numpy.sum(loop[:, 0] * numpy.roll(loop[:, 1], -1) - numpy.roll(loop[:, 0], -1) * loop[:, 1]))))
    if len(loops) < 2:
        return board, []
    joints = [joint["points"] for joint in board.joints(loops[0])]
    return board, [loop for loop in loops[1:] if not any(contains(loop, points).any() for points in joints)]


def to_local(board, plan):
    plan = numpy.asarray(plan, dtype=float)
    return numpy.c_[plan, numpy.zeros(len(plan)), numpy.ones(len(plan))] @ numpy.array(board.matrix).T[:, :3]


def face_holes(part, name):
    face = face_axes(part, frame_of(part), name)
    bm = bmesh.new()
    try:
        bm.from_mesh(part.data)
        flat_faces(bm, face, part.name)
    except BridgeError:
        return face, []
    finally:
        bm.free()
    return face, [numpy.asarray(loop, dtype=float) for loop in face.holes()]


def earlier_carving(part, board, openings):
    found = []
    for name in PLAN_FACES:
        face, holes = face_holes(part, name)
        for hole in holes:
            local = numpy.array([face.origin + face.u * x + face.v * y for x, y in hole])
            plan = (numpy.c_[local, numpy.ones(len(local))] @ numpy.array(board.inverse).T)[:, :2]
            if not any(contains(plan, opening).any() or contains(opening, plan).any() for opening in openings):
                found.append((name, plan))
    return found


def too_close(polygon, others, bar):
    polygon = numpy.asarray(polygon, dtype=float)
    for index, other in enumerate(others):
        other = numpy.asarray(other, dtype=float)
        if box_gap(polygon, other) >= bar:
            continue
        if overlapping(polygon, other):
            return index, 0.0
        width = gap(polygon, other)[0]
        if width < bar:
            return index, width
    return None

