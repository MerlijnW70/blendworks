import math
import cadquery as cq
L, W, H = (0.46, 0.22, 0.2)
T = 0.0015
TY0, TY1 = (0.125, 0.235)
TZ0, TZ1 = (0.17, 0.23)
AT = 0.003
AW = 0.015

def open_box(x0, x1, y0, y1, z0, z1, t=T):
    outer = cq.Workplane('XY').box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
    inner = cq.Workplane('XY').box(x1 - x0 - 2 * t, y1 - y0 - 2 * t, z1 - z0, centered=False).translate((x0 + t, y0 + t, z0 + t))
    return outer.cut(inner)

def arm(xface, side, p0, p1):
    dy, dz = (p1[0] - p0[0], p1[1] - p0[1])
    ln = math.hypot(dy, dz)
    ang = math.degrees(math.atan2(dz, dy))
    b = cq.Workplane('XY').box(AT, ln + AW, AW).edges('|X').fillet(AW / 2 - 0.0001).rotate((0, 0, 0), (1, 0, 0), ang)
    cx = xface + side * AT / 2
    return b.translate((cx, (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2))

def rivet(xface, side, p):
    x0 = xface + side * AT
    c = cq.Workplane('YZ').circle(0.004).extrude(0.002 * side).translate((x0, p[0], p[1]))
    return c
ARMS = [((0.07, 0.185), (0.17, 0.215)), ((0.03, 0.15), (0.13, 0.18))]

def parts():
    p = {}
    p['base'] = open_box(-L / 2, L / 2, -W / 2, W / 2, 0, H)
    p['tray_front'] = open_box(-L / 2, L / 2, -TY1, -TY0, TZ0, TZ1)
    p['tray_back'] = open_box(-L / 2, L / 2, TY0, TY1, TZ0, TZ1)
    for tray, sy in (('front', -1), ('back', 1)):
        for end, sx in (('r', 1), ('l', -1)):
            xf = sx * L / 2
            for i, (a, b) in enumerate(ARMS):
                pa, pb = ((sy * a[0], a[1]), (sy * b[0], b[1]))
                p[f'arm_{tray}_{end}{i}'] = arm(xf, sx, pa, pb)
                p[f'rivet_{tray}_{end}{i}_base'] = rivet(xf, sx, pa)
                p[f'rivet_{tray}_{end}{i}_tray'] = rivet(xf, sx, pb)
    lid = cq.Workplane('XY').box(L, W + 0.0075, T, centered=False).translate((-L / 2, -W / 2, H))
    lip = cq.Workplane('XY').box(L, T, 0.008 + T, centered=False).translate((-L / 2, -W / 2 - T, H - 0.008))
    p['lid'] = lid.union(lip)
    leaf = cq.Workplane('XY').box(0.4, 0.0045, 0.027, centered=False).translate((-0.2, W / 2, 0.17))
    barrel = cq.Workplane('YZ').circle(0.003).extrude(0.4).translate((-0.2, W / 2 + 0.0045, H - 0.003))
    p['hinge'] = leaf.union(barrel)
    for n, cx in (('catch_l', -0.12), ('catch_r', 0.12)):
        p[n] = cq.Workplane('XY').box(0.03, 0.008, H - 0.008 - 0.165, centered=False).edges('|Y').fillet(0.003).translate((cx - 0.015, -W / 2 - 0.008, 0.165))
    top = H + T
    for n, cx in (('handle_bracket_l', -0.08), ('handle_bracket_r', 0.08)):
        p[n] = cq.Workplane('XY').box(0.012, 0.02, 0.02, centered=False).translate((cx - 0.006, -0.01, top))
    p['handle_grip'] = cq.Workplane('XY').box(0.2, 0.024, 0.02, centered=False).edges('|X').fillet(0.008).translate((-0.1, -0.012, top + 0.02))
    floor = TZ0 + T
    yc = -(TY0 + TY1) / 2
    p['hammer_head'] = cq.Workplane('XY').box(0.025, 0.1, 0.025, centered=False).translate((0.1075, yc - 0.05, floor))
    p['hammer_handle'] = cq.Workplane('XY').box(0.3, 0.03, 0.022, centered=False).edges('|X').fillet(0.006).translate((-0.1675, yc - 0.015, floor))
    yb = (TY0 + TY1) / 2
    d = 0.034
    hz = floor + d * math.cos(math.radians(30)) / 2
    p['screwdriver_handle'] = cq.Workplane('YZ').polygon(6, d).extrude(0.1).translate((-0.12, yb, hz))
    p['screwdriver_shaft'] = cq.Workplane('YZ').circle(0.003).extrude(0.15).translate((-0.03, yb, hz))
    return p

def connections():
    c = []
    for tray in ('front', 'back'):
        for end in ('r', 'l'):
            for i in range(2):
                a = f'arm_{tray}_{end}{i}'
                c += [{'a': a, 'b': 'base', 'kind': 'pivot'}, {'a': a, 'b': f'tray_{tray}', 'kind': 'pivot'}, {'a': f'rivet_{tray}_{end}{i}_base', 'b': a, 'kind': 'pivot'}, {'a': f'rivet_{tray}_{end}{i}_tray', 'b': a, 'kind': 'pivot'}]
    c += [{'a': 'lid', 'b': 'base', 'kind': 'rest'}, {'a': 'hinge', 'b': 'base', 'kind': 'weld'}, {'a': 'hinge', 'b': 'lid', 'kind': 'hinge'}, {'a': 'catch_l', 'b': 'base', 'kind': 'weld'}, {'a': 'catch_r', 'b': 'base', 'kind': 'weld'}, {'a': 'catch_l', 'b': 'lid', 'kind': 'snap'}, {'a': 'catch_r', 'b': 'lid', 'kind': 'snap'}, {'a': 'handle_bracket_l', 'b': 'lid', 'kind': 'weld'}, {'a': 'handle_bracket_r', 'b': 'lid', 'kind': 'weld'}, {'a': 'handle_grip', 'b': 'handle_bracket_l', 'kind': 'pivot'}, {'a': 'handle_grip', 'b': 'handle_bracket_r', 'kind': 'pivot'}, {'a': 'hammer_handle', 'b': 'hammer_head', 'kind': 'interference_fit'}, {'a': 'hammer_head', 'b': 'tray_front', 'kind': 'rest'}, {'a': 'hammer_handle', 'b': 'tray_front', 'kind': 'rest'}, {'a': 'screwdriver_shaft', 'b': 'screwdriver_handle', 'kind': 'press_fit'}, {'a': 'screwdriver_handle', 'b': 'tray_back', 'kind': 'rest'}]
    return c

def materials():
    m = {}
    for n in parts():
        m[n] = 'steel'
    m['hammer_handle'] = 'wood'
    m['screwdriver_handle'] = 'plastic'
    m['handle_grip'] = 'plastic'
    return m
