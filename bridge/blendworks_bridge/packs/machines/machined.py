import numpy
from mathutils import Vector

from .block_cavities import bank_matrix
from .crank_layout import block_length, main_bore, pin_bore, wrist_bore
from .engine_crank import flange_radius, pin_centre
from .engine_piston import ring_layout
from .engine_head import cam_bore, head_top, journal_radius
from .engine_manifolds import port_frame

PLANE_TOLERANCE = 0.0003
ALIGNMENT = 0.999
RADIUS_TOLERANCE = 0.0004
AXIAL_LIMIT = 0.08
SEAT_SHARE = 0.12


def block_surfaces(design):
    x0, x1 = block_length(design)
    planes = [((x0, 0.0, 0.0), (-1.0, 0.0, 0.0)), ((x1, 0.0, 0.0), (1.0, 0.0, 0.0)), ((0.0, 0.0, -design.skirt_depth), (0.0, 0.0, -1.0)),
              ((0.0, 0.0, 0.0), (0.0, 0.0, 1.0))]
    cylinders = [((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), main_bore(design))]
    for angle in design.bank_angles():
        matrix = bank_matrix(angle)
        planes.append((tuple(matrix @ Vector((0.0, 0.0, design.deck_height))), tuple(matrix.to_3x3() @ Vector((0.0, 0.0, 1.0)))))
    for cylinder in design.layout_of:
        matrix = bank_matrix(cylinder.bank_angle, cylinder.x)
        cylinders.append((tuple(matrix @ Vector((0.0, 0.0, 0.0))), tuple(matrix.to_3x3() @ Vector((0.0, 0.0, 1.0))), design.bore / 2.0))
    return planes, cylinders


def head_surfaces(design, sides):
    x0, x1 = block_length(design)
    floor = design.deck_height + design.gasket
    planes = [((x0, 0.0, 0.0), (-1.0, 0.0, 0.0)), ((x1, 0.0, 0.0), (1.0, 0.0, 0.0)), ((0.0, 0.0, floor), (0.0, 0.0, -1.0)),
              ((0.0, 0.0, head_top(design, sides)), (0.0, 0.0, 1.0))]
    cylinders = []
    for side in sides.values():
        u, w = side.cam_axis(design)
        cylinders.append(((0.0, u, w), (1.0, 0.0, 0.0), cam_bore(side)))
        du, dw = side.axis(design)
        su, sw = side.along(design, 0.0)
        for cylinder in design.layout_of:
            for offset in side.offsets_x:
                cylinders.append(((cylinder.x + offset, su, sw), (0.0, du, dw), side.bucket / 2.0 + 0.00005))
    return planes, cylinders


def cam_cap_surfaces(design, sides):
    planes, cylinders = [], []
    for side in sides.values():
        u, w = side.cam_axis(design)
        planes.append(((0.0, u, w), (0.0, 0.0, -1.0)))
        cylinders.append(((0.0, u, w), (1.0, 0.0, 0.0), cam_bore(side)))
    return planes, cylinders


def intake_surfaces(design, engine_sides):
    planes = []
    for bank, sides in engine_sides.items():
        for cylinder in design.bank_cylinders(bank):
            point, normal = port_frame(design, bank, sides["intake"], cylinder)
            planes.append((tuple(point - normal * 0.0005), tuple(-normal)))
    return planes, []


def surfaces(engine, key):
    design, role = engine.design, engine.roles[key]
    if role in ("block", "main_cap"):
        return block_surfaces(design)
    if role == "head":
        return head_surfaces(design, engine.sides[engine.banks[key]])
    if role == "cam_cap":
        return cam_cap_surfaces(design, engine.sides[engine.banks[key]])
    if role == "intake":
        return intake_surfaces(design, engine.sides)
    if role == "crankshaft":
        return crank_surfaces(design)
    if role == "rod":
        return [], [((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), pin_bore(design)),
                    ((0.0, 0.0, design.rod_length), (1.0, 0.0, 0.0), wrist_bore(design))]
    if role == "piston":
        radius = design.bore / 2.0 - design.piston_clearance / 2.0
        skirt_top = ring_layout(design)[-1][0] - design.bore * 0.02
        return [], [((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), radius, (design.compression_height - design.piston_length - 0.001, skirt_top))]
    if role == "valve":
        side = engine.sides[engine.banks[key]][key.split("_")[2]]
        return [], [], [((0.0, 0.0, 1.0), SEAT_SHARE * side.diameter)]
    return [], []


def crank_surfaces(design):
    cylinders = [((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), design.main_journal / 2.0), ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), design.main_journal / 2.0 * 0.72),
                 ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), flange_radius(design))]
    for cylinder in design.layout_of:
        y, z = pin_centre(design, cylinder)
        cylinders.append(((0.0, y, z), (1.0, 0.0, 0.0), design.pin_journal / 2.0))
    return [], cylinders


def machined_faces(engine, key, obj):
    found = surfaces(engine, key)
    planes, cylinders = found[:2]
    lows = found[2] if len(found) > 2 else []
    mesh = obj.data
    if not mesh.polygons:
        return []
    count = len(mesh.polygons)
    centres = numpy.empty(count * 3)
    normals = numpy.empty(count * 3)
    mesh.polygons.foreach_get("center", centres)
    mesh.polygons.foreach_get("normal", normals)
    centres, normals = centres.reshape(-1, 3), normals.reshape(-1, 3)
    chosen = numpy.zeros(count, dtype=bool)
    for point, normal in planes:
        normal = numpy.array(normal) / numpy.linalg.norm(normal)
        on = numpy.abs((centres - numpy.array(point)) @ normal) < PLANE_TOLERANCE
        chosen |= on & (normals @ normal > ALIGNMENT)
    for cylinder in cylinders:
        point, axis, radius = cylinder[:3]
        low, high = cylinder[3] if len(cylinder) > 3 else (-numpy.inf, numpy.inf)
        axis = numpy.array(axis) / numpy.linalg.norm(axis)
        offset = centres - numpy.array(point)
        along = offset @ axis
        radial = offset - numpy.outer(along, axis)
        distance = numpy.linalg.norm(radial, axis=1)
        chosen |= (numpy.abs(distance - radius) < RADIUS_TOLERANCE + radius * 0.003) & (numpy.abs(normals @ axis) < AXIAL_LIMIT) & (along > low) & (along < high)
    for axis, limit in lows:
        chosen |= centres @ numpy.array(axis) < limit
    return [int(index) for index in numpy.nonzero(chosen)[0]]

