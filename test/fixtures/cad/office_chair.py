import math
import cadquery as cq
N = 5
R_CASTOR = 0.32
ARM_BOT, ARM_TOP = (0.085, 0.115)

def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane('XY').box(x1 - x0, y1 - y0, z1 - z0).translate(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))

def cyl(r, z0, z1, x=0.0, y=0.0):
    return cq.Workplane('XY').circle(r).extrude(z1 - z0).translate((x, y, z0))

def _place(wp, ang):
    a = math.radians(ang)
    return wp.rotate((0, 0, 0), (0, 0, 1), ang).translate((R_CASTOR * math.cos(a), R_CASTOR * math.sin(a), 0))

def _angles():
    return [90 + 72 * i for i in range(N)]

def parts():
    p = {}
    base = cyl(0.045, ARM_BOT, 0.15)
    for ang in _angles():
        arm = box(0.03, 0.345, -0.0225, 0.0225, ARM_BOT, ARM_TOP).rotate((0, 0, 0), (0, 0, 1), ang)
        base = base.union(arm)
    base = base.cut(cyl(0.025, 0.1, 0.16))
    p['base'] = base
    for i, ang in enumerate(_angles()):
        wheel = cq.Workplane('XZ').circle(0.025).extrude(0.01, both=True).translate((0, 0, 0.025))
        fork = box(-0.015, 0.015, 0.01, 0.015, 0.02, 0.06).union(box(-0.015, 0.015, -0.015, -0.01, 0.02, 0.06)).union(box(-0.015, 0.015, -0.015, 0.015, 0.06, 0.07))
        stem = cyl(0.005, 0.07, ARM_BOT)
        p[f'castor_wheel_{i}'] = _place(wheel, ang)
        p[f'castor_fork_{i}'] = _place(fork, ang)
        p[f'castor_stem_{i}'] = _place(stem, ang)
    p['gas_cylinder'] = cyl(0.025, 0.1, 0.36)
    p['gas_piston'] = cyl(0.014, 0.36, 0.45)
    p['mechanism_plate'] = box(-0.125, 0.125, -0.11, 0.125, 0.45, 0.47)
    p['seat_pan'] = box(-0.24, 0.24, -0.23, 0.23, 0.47, 0.482)
    p['seat_foam'] = box(-0.24, 0.24, -0.23, 0.23, 0.482, 0.552).edges('|Z').fillet(0.04).faces('>Z').edges().fillet(0.02)
    bar = box(-0.03, 0.03, 0.05, 0.32, 0.43, 0.45).union(box(-0.03, 0.03, 0.3, 0.32, 0.43, 0.8))
    p['back_bar'] = bar
    p['back_pan'] = box(-0.22, 0.22, 0.288, 0.3, 0.6, 1.05)
    p['back_foam'] = box(-0.22, 0.22, 0.238, 0.288, 0.6, 1.05).edges('|Y').fillet(0.04).faces('<Y').edges().fillet(0.015)
    for side, s in (('left', -1), ('right', 1)):
        x_in, x_out = (0.13, 0.28)
        xa, xb = sorted((s * x_in, s * x_out))
        xu0, xu1 = sorted((s * 0.26, s * 0.28))
        bracket = box(xa, xb, -0.03, 0.03, 0.455, 0.47).union(box(xu0, xu1, -0.03, 0.03, 0.455, 0.7))
        p[f'arm_bracket_{side}'] = bracket
        p[f'arm_pad_{side}'] = box(s * 0.27 - 0.035, s * 0.27 + 0.035, -0.13, 0.12, 0.7, 0.73).edges('|Z').fillet(0.02)
    return p

def connections():
    c = []
    for i in range(N):
        c.append({'a': f'castor_wheel_{i}', 'b': f'castor_fork_{i}', 'kind': 'pivot'})
        c.append({'a': f'castor_stem_{i}', 'b': f'castor_fork_{i}', 'kind': 'press_fit'})
        c.append({'a': f'castor_stem_{i}', 'b': 'base', 'kind': 'press_fit'})
    c += [{'a': 'gas_cylinder', 'b': 'base', 'kind': 'press_fit'}, {'a': 'gas_piston', 'b': 'gas_cylinder', 'kind': 'slide'}, {'a': 'gas_piston', 'b': 'mechanism_plate', 'kind': 'press_fit'}, {'a': 'mechanism_plate', 'b': 'seat_pan', 'kind': 'screw'}, {'a': 'seat_foam', 'b': 'seat_pan', 'kind': 'glue'}, {'a': 'back_bar', 'b': 'mechanism_plate', 'kind': 'bolt'}, {'a': 'back_pan', 'b': 'back_bar', 'kind': 'bolt'}, {'a': 'back_foam', 'b': 'back_pan', 'kind': 'glue'}]
    for side in ('left', 'right'):
        c.append({'a': f'arm_bracket_{side}', 'b': 'seat_pan', 'kind': 'screw'})
        c.append({'a': f'arm_pad_{side}', 'b': f'arm_bracket_{side}', 'kind': 'screw'})
    return c

def materials():
    m = {'base': 'aluminium', 'gas_cylinder': 'steel', 'gas_piston': 'steel', 'mechanism_plate': 'steel', 'seat_pan': 'plywood', 'seat_foam': 'foam', 'back_bar': 'steel', 'back_pan': 'plywood', 'back_foam': 'foam'}
    for i in range(N):
        m[f'castor_wheel_{i}'] = 'rubber'
        m[f'castor_fork_{i}'] = 'plastic'
        m[f'castor_stem_{i}'] = 'steel'
    for side in ('left', 'right'):
        m[f'arm_bracket_{side}'] = 'steel'
        m[f'arm_pad_{side}'] = 'plastic'
    return m
