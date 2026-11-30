from mathutils import Matrix, Vector

from .block_cavities import bank_matrix
from .crank_layout import block_length
from .engine_head import head_top, port_exit, port_radius
from .mesh_kit import along_x, boolean, new_object, pipe, revolve, rounded_rectangle, shade, smooth_path, transformed, prism
from .valve_layout import plug_point, plug_radius

RUNNER_WALL = 0.003
FLANGE_THICKNESS = 0.008
PLENUM_RADIUS_RATIO = 0.55
RUNNER_GROWTH = 1.15
INLINE_PLENUM_REACH = 0.15
INLINE_PLENUM_DROP = 0.08
VALLEY_PLENUM_RISE = 0.06
EXHAUST_REACH = 0.07
EXHAUST_DROP = 0.07


def port_frame(design, bank, side, cylinder):
    matrix = bank_matrix(design.bank_angles()[bank])
    x, u, w = port_exit(design, side, cylinder.x)
    point = matrix @ Vector((x, u, w))
    normal = (matrix.to_3x3() @ Vector((0.0, side.sign, 0.0))).normalized()
    return point, normal


def runner_radius(side):
    return port_radius(side) * RUNNER_GROWTH


def flange(point, normal, radius):
    outline = rounded_rectangle(radius * 2.0 + 0.016, radius * 2.0 + 0.012, 0.004, 3)
    bm = prism(outline, 0.0, FLANGE_THICKNESS)
    rotation = Vector((0.0, 0.0, 1.0)).rotation_difference(normal).to_matrix().to_4x4()
    return transformed(bm, Matrix.Translation(point) @ rotation)


def plenum_line(design, engine_sides):
    if design.layout == "v":
        top = max((bank_matrix(design.bank_angles()[bank]) @ Vector((0.0, 0.0, head_top(design, sides)))).z for bank, sides in engine_sides.items())
        return 0.0, top + VALLEY_PLENUM_RISE
    side = engine_sides[0]["intake"]
    point, normal = port_frame(design, 0, side, design.layout_of[0])
    return point.y + normal.y * INLINE_PLENUM_REACH, point.z - INLINE_PLENUM_DROP


def intake_paths(design, engine_sides):
    plenum_y, plenum_z = plenum_line(design, engine_sides)
    paths = []
    for bank, sides in engine_sides.items():
        side = sides["intake"]
        for cylinder in design.bank_cylinders(bank):
            point, normal = port_frame(design, bank, side, cylinder)
            start = point - normal * 0.002
            out = point + normal * 0.05
            end = Vector((cylinder.x, plenum_y, plenum_z))
            if design.layout == "v":
                middle = Vector((cylinder.x, (out.y + plenum_y) / 2.0, plenum_z + 0.02))
            else:
                middle = Vector((cylinder.x, out.y + normal.y * 0.06, point.z + 0.02))
            paths.append((side, [tuple(start), tuple(out), tuple(middle), tuple(end)], point, normal))
    return paths


def build_intake(ctx, name, design, engine_sides, parent):
    paths = intake_paths(design, engine_sides)
    side = paths[0][0]
    radius = runner_radius(side)
    plenum_y, plenum_z = plenum_line(design, engine_sides)
    x0, x1 = block_length(design)
    plenum_r = PLENUM_RADIUS_RATIO * design.bore
    plenum = transformed(revolve([(0.0, x0 - 0.02), (plenum_r * 0.8, x0 - 0.02), (plenum_r, x0 + 0.01), (plenum_r, x1 - 0.01), (plenum_r * 0.85, x1),
                                  (0.0, x1)], 48), Matrix.Translation((0.0, plenum_y, plenum_z)) @ along_x())
    throttle = transformed(revolve([(0.0, x0 - 0.07), (radius * 1.5, x0 - 0.07), (radius * 1.5, x0 - 0.015), (0.0, x0 - 0.015)], 40),
                           Matrix.Translation((0.0, plenum_y, plenum_z)) @ along_x())
    outer = [pipe(smooth_path(points, 6), radius + RUNNER_WALL, 20) for _, points, _, _ in paths]
    flanges = [flange(point - normal * 0.0005, normal, radius) for _, _, point, normal in paths]
    obj = new_object(ctx, name, plenum, parent)
    boolean(ctx, obj, outer + flanges + [throttle], "UNION")
    inner = [pipe(smooth_path([tuple(Vector(points[0]) - Vector(normal) * 0.01)] + points[1:], 6), radius, 20) for _, points, _, normal in paths]
    hollow = transformed(revolve([(0.0, x0 - 0.08), (radius * 1.2, x0 - 0.08), (radius * 1.2, x0 + 0.005), (plenum_r - RUNNER_WALL, x0 + 0.01),
                                  (plenum_r - RUNNER_WALL, x1 - 0.01 - RUNNER_WALL), (0.0, x1 - 0.01 - RUNNER_WALL)], 48),
                         Matrix.Translation((0.0, plenum_y, plenum_z)) @ along_x())
    boolean(ctx, obj, inner + [hollow], "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj, paths


def exhaust_paths(design, bank, sides):
    side = sides["exhaust"]
    cylinders = design.bank_cylinders(bank)
    first_point, normal = port_frame(design, bank, side, cylinders[0])
    collector_out = first_point + normal * EXHAUST_REACH
    collector_z = first_point.z - EXHAUST_DROP
    rear = max(cylinder.x for cylinder in cylinders)
    paths = []
    for cylinder in cylinders:
        point, normal = port_frame(design, bank, side, cylinder)
        bend = point + normal * 0.035
        down = Vector((min(cylinder.x + 0.03, rear), collector_out.y, collector_z))
        paths.append([tuple(point - normal * 0.002), tuple(bend), tuple(Vector((cylinder.x, collector_out.y, (point.z + collector_z) / 2.0))), tuple(down)])
    log = [(cylinders[0].x - 0.01, collector_out.y, collector_z), (rear + 0.03, collector_out.y, collector_z),
           (rear + 0.07, collector_out.y, collector_z - 0.03), (rear + 0.08, collector_out.y, collector_z - 0.09)]
    return side, paths, log


def build_exhaust(ctx, name, design, bank, sides, parent):
    side, paths, log = exhaust_paths(design, bank, sides)
    radius = port_radius(side) * 1.05
    log_radius = radius * 1.35
    obj = new_object(ctx, name, pipe(smooth_path(log, 6), log_radius + RUNNER_WALL * 1.6, 24), parent)
    flanges = []
    for cylinder in design.bank_cylinders(bank):
        point, normal = port_frame(design, bank, side, cylinder)
        flanges.append(flange(point - normal * 0.0005, normal, radius))
    outer = [pipe(smooth_path(points, 6), radius + RUNNER_WALL * 1.6, 20) for points in paths]
    end = Vector(log[-1])
    outlet = transformed(revolve([(0.0, 0.0), (log_radius + 0.012, 0.0), (log_radius + 0.012, FLANGE_THICKNESS), (0.0, FLANGE_THICKNESS)], 32),
                         Matrix.Translation(end))
    boolean(ctx, obj, outer + flanges + [outlet], "UNION")
    inner = [pipe(smooth_path([tuple(Vector(points[0]) - (Vector(points[1]) - Vector(points[0])).normalized() * 0.01)] + points[1:], 6), radius, 20)
             for points in paths]
    log_inner = pipe(smooth_path([(log[0][0] + 0.004,) + tuple(log[0][1:])] + log[1:-1] + [tuple(end - Vector((0.0, 0.0, 0.02)))], 6), log_radius, 24)
    boolean(ctx, obj, inner + [log_inner], "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj


def plug_axis(design, bank, cylinder):
    matrix = bank_matrix(design.bank_angles()[bank])
    x, u = plug_point(design)
    return matrix @ Matrix.Translation((cylinder.x + x, u, 0.0))


def build_spark_plug(ctx, name, design, parent):
    floor = design.deck_height + design.gasket
    radius = plug_radius(design)
    seat = floor + design.roof_height + design.bore * 0.22
    thread_low = floor + design.roof_height - 0.001
    hex_radius = radius * 1.15
    profile = [(0.0, thread_low), (radius * 0.4, thread_low), (radius - 0.0003, thread_low + 0.0006), (radius - 0.0003, seat - 0.0015),
               (radius * 1.3, seat - 0.0015), (radius * 1.3, seat), (hex_radius, seat), (hex_radius, seat + 0.012), (radius * 0.75, seat + 0.014),
               (radius * 0.55, seat + 0.016), (radius * 0.55, seat + 0.04), (radius * 0.3, seat + 0.042), (radius * 0.3, seat + 0.05), (0.0, seat + 0.05)]
    return new_object(ctx, name, revolve(profile, 24), parent)


def build_coil(ctx, name, design, cover_top, parent):
    radius = plug_radius(design)
    seat = design.deck_height + design.gasket + design.roof_height + design.bore * 0.22
    low = seat + 0.045
    profile = [(0.0, low), (radius * 0.85, low), (radius * 0.95, low + 0.01), (radius * 1.1, cover_top - 0.015), (radius * 1.6, cover_top - 0.012),
               (radius * 1.6, cover_top + 0.012), (0.0, cover_top + 0.012)]
    obj = new_object(ctx, name, revolve(profile, 32), parent)
    connector = prism(rounded_rectangle(0.03, 0.018, 0.003, 3), cover_top + 0.012, cover_top + 0.03)
    boolean(ctx, obj, [connector], "UNION")
    shade(obj.data, 35.0)
    return obj

