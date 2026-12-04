import math
import cadquery as cq
R = 0.0125
ZP0, ZP1 = (0.88, 0.883)
ZC1 = 0.893
ZTOP = 0.855
ZFOOT = 0.016
OUTLINE = [(-0.6, -0.19), (0.05, -0.19), (0.3, -0.16), (0.45, -0.115), (0.55, -0.065), (0.6, 0.0), (0.55, 0.065), (0.45, 0.115), (0.3, 0.16), (0.05, 0.19), (-0.6, 0.19)]

def _slab(z0, z1):
    s = cq.Workplane('XY').workplane(offset=z0).polyline(OUTLINE).close().extrude(z1 - z0)
    try:
        s = s.edges('|Z').fillet(0.015)
    except Exception:
        pass
    return s

def _cyl(p0, p1, r):
    v = cq.Vector(*p1) - cq.Vector(*p0)
    return cq.Solid.makeCylinder(r, v.Length, cq.Vector(*p0), v.normalized())

def _leg(x_top, x_foot, y_side, y_top_half, y_foot_half):
    s = _cyl((x_top, -y_top_half, ZTOP), (x_top, y_top_half, ZTOP), R)
    s = s.fuse(_cyl((x_foot, -y_foot_half, ZFOOT), (x_foot, y_foot_half, ZFOOT), R))
    for y in (-y_side, y_side):
        s = s.fuse(_cyl((x_top, y, ZTOP), (x_foot, y, ZFOOT), R))
    return s.clean()
XA_TOP, XA_FOOT = (0.15, -0.4)
XB_TOP, XB_FOOT = (-0.3, 0.25)
YA, YB = (0.16, 0.135)
t = (XA_TOP - XB_TOP) / (XA_TOP - XA_FOOT + (XB_FOOT - XB_TOP))
XP = XA_TOP + t * (XA_FOOT - XA_TOP)
ZPV = ZTOP + t * (ZFOOT - ZTOP)
PIN_R = 0.005

def parts():
    p = {}
    plate = _slab(ZP0, ZP1)
    pts = []
    x = -0.54
    while x < 0.36:
        y = -0.14
        while y < 0.141:
            pts.append((x, y))
            y += 0.035
        x += 0.035
    holes = cq.Workplane('XY').workplane(offset=ZP0 - 0.001).pushPoints(pts).circle(0.004).extrude(0.006)
    p['top_plate'] = plate.cut(holes)
    p['cover'] = _slab(ZP1, ZC1)
    for side, sy in (('l', 1), ('r', -1)):
        b = cq.Workplane('XY').box(0.05, 0.02, ZP0 - 0.835).translate((XA_TOP, sy * 0.11, (ZP0 + 0.835) / 2))
        b = b.cut(cq.Workplane('XY').add(_cyl((XA_TOP, -0.2, ZTOP), (XA_TOP, 0.2, ZTOP), R)))
        p[f'bracket_{side}'] = b
        rail = cq.Workplane('XY').box(0.3, 0.02, ZP0 - (ZTOP + R)).translate((-0.3, sy * 0.1, (ZP0 + ZTOP + R) / 2))
        p[f'rail_{side}'] = rail
    pin = _cyl((XP, -0.175, ZPV), (XP, 0.175, ZPV), PIN_R)
    for sy in (1, -1):
        y0 = sy * (YA + R)
        pin = pin.fuse(_cyl((XP, y0, ZPV), (XP, y0 + sy * 0.006, ZPV), 0.01))
    leg_a = _leg(XA_TOP, XA_FOOT, YA, YA + R, 0.215).cut(_cyl((XP, -0.3, ZPV), (XP, 0.3, ZPV), PIN_R))
    leg_b = _leg(XB_TOP, XB_FOOT, YB, YB, 0.215).cut(_cyl((XP, -0.3, ZPV), (XP, 0.3, ZPV), PIN_R))
    p['leg_a'] = cq.Workplane('XY').add(leg_a)
    p['leg_b'] = cq.Workplane('XY').add(leg_b)
    p['pivot_pin'] = cq.Workplane('XY').add(pin.clean())
    for leg, xf in (('a', XA_FOOT), ('b', XB_FOOT)):
        for side, sy in (('l', 1), ('r', -1)):
            f = cq.Workplane('XY').box(0.036, 0.04, 2 * ZFOOT).translate((xf, sy * 0.195, ZFOOT))
            f = f.cut(cq.Workplane('XY').add(_cyl((xf, -0.3, ZFOOT), (xf, 0.3, ZFOOT), R)))
            p[f'foot_{leg}_{side}'] = f
    rest = cq.Workplane('XY').box(0.36, 0.28, 0.003).translate((-0.66, 0, ZP0 - 0.0015))
    rest = rest.edges('|Z').fillet(0.02)
    p['iron_rest'] = rest
    p['rest_lip'] = cq.Workplane('XY').box(0.006, 0.28, 0.012).translate((-0.837, 0, ZP0 + 0.006))
    xc = -0.72
    sole_pts = [(xc - 0.055, -0.125), (xc + 0.055, -0.125), (xc + 0.055, 0.0), (xc + 0.02, 0.09), (xc, 0.125), (xc - 0.02, 0.09), (xc - 0.055, 0.0)]
    sole = cq.Workplane('XY').workplane(offset=ZP0).polyline(sole_pts).close().extrude(0.01)
    p['iron_soleplate'] = sole
    body_pts = [(xc - 0.045, -0.115), (xc + 0.045, -0.115), (xc + 0.045, 0.0), (xc + 0.014, 0.08), (xc, 0.105), (xc - 0.014, 0.08), (xc - 0.045, 0.0)]
    body = cq.Workplane('XY').workplane(offset=ZP0 + 0.01).polyline(body_pts).close().extrude(0.045)
    try:
        body = body.edges('>Z').fillet(0.012)
    except Exception:
        pass
    zb = ZP0 + 0.055
    handle = cq.Workplane('XY').box(0.03, 0.17, 0.02).translate((xc, -0.02, zb + 0.045))
    post_r = cq.Workplane('XY').box(0.03, 0.03, 0.036).translate((xc, -0.09, zb + 0.017))
    post_f = cq.Workplane('XY').box(0.03, 0.03, 0.036).translate((xc, 0.05, zb + 0.017))
    p['iron_body'] = body.union(post_r).union(post_f).union(handle)
    return p

def connections():
    c = [{'a': 'cover', 'b': 'top_plate', 'kind': 'rest'}, {'a': 'leg_a', 'b': 'pivot_pin', 'kind': 'pivot'}, {'a': 'leg_b', 'b': 'pivot_pin', 'kind': 'pivot'}, {'a': 'leg_a', 'b': 'leg_b', 'kind': 'pivot'}, {'a': 'iron_rest', 'b': 'top_plate', 'kind': 'screw'}, {'a': 'rest_lip', 'b': 'iron_rest', 'kind': 'weld'}, {'a': 'iron_soleplate', 'b': 'iron_rest', 'kind': 'rest'}, {'a': 'iron_body', 'b': 'iron_soleplate', 'kind': 'screw'}]
    for s in ('l', 'r'):
        c += [{'a': f'bracket_{s}', 'b': 'top_plate', 'kind': 'weld'}, {'a': f'rail_{s}', 'b': 'top_plate', 'kind': 'weld'}, {'a': 'leg_a', 'b': f'bracket_{s}', 'kind': 'hinge'}, {'a': 'leg_b', 'b': f'rail_{s}', 'kind': 'slide'}, {'a': f'foot_a_{s}', 'b': 'leg_a', 'kind': 'press_fit'}, {'a': f'foot_b_{s}', 'b': 'leg_b', 'kind': 'press_fit'}]
    return c

def materials():
    m = {k: 'steel' for k in parts()}
    m['cover'] = 'fabric'
    for k in list(m):
        if k.startswith('foot_'):
            m[k] = 'rubber'
    m['iron_soleplate'] = 'aluminium'
    m['iron_body'] = 'plastic'
    return m
