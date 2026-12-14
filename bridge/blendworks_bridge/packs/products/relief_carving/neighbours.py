import numpy

from ....core.errors import bad_args
from ..carving_common.openings import PLAN_FACES, face_holes, through_openings, to_local, too_close
from ..tracery.layout import overlapping
from ..tracery.limits import LEAST_BAR


def neighbour_problem(obj, face, field):
    outline = field.outline()
    if face.name in PLAN_FACES:
        board, openings = through_openings(obj)
        plans = [face.to_face(to_local(board, opening))[:, :2] for opening in openings]
        near = too_close(outline, plans, float(LEAST_BAR))
        if near is not None:
            raise bad_args(f"the field comes within {near[1] * 1000:.1f} mm of a pierced opening in {obj.name}; leave a bar of at least {float(LEAST_BAR) * 1000:.1f} mm")
    flat, holes = face_holes(obj, face.name)
    for hole in holes:
        local = numpy.array([flat.origin + flat.u * x + flat.v * y for x, y in hole])
        plan = face.to_face(local)[:, :2]
        if overlapping(outline, plan):
            where = plan.mean(axis=0)
            raise bad_args(f"the field overlaps carving already cut into the {face.name} face of {obj.name} near [{where[0]:.3f}, {where[1]:.3f}] m; "
                           f"move the field clear of it")
