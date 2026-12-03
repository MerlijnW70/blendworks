import math
import cadquery as cq
R_RAIL = 0.0165
P0 = (0.6, 0.065, 0.24)
P1 = (-0.9, 0.28, 0.52)
AX_X, AX_Z = (0.55, 0.19)
R_AXLE = 0.008

def rail_at(x, side=1):
    t = (P0[0] - x) / (P0[0] - P1[0])
    y = P0[1] + (P1[1] - P0[1]) * t
    z = P0[2] + (P1[2] - P0[2]) * t
    return (x, side * y, z)

def cyl(r, a, b):
    a = cq.Vector(*a)
    b = cq.Vector(*b)
    d = b - a
    return cq.Solid.makeCylinder(r, d.Length, a, d.normalized())

def tube(ro, ri, a, b):
    return cyl(ro, a, b).cut(cyl(ri, a, b))

def rail(side):
    return cyl(R_RAIL, (P0[0], side * P0[1], P0[2]), (P1[0], side * P1[1], P1[2]))

def build():
    p = {}
    rl, rr = (rail(1), rail(-1))
    for sd, n in ((1, 'rail_handle_left'), (-1, 'rail_handle_right')):
        p[n] = tube(R_RAIL, R_RAIL - 0.0015, (P0[0], sd * P0[1], P0[2]), (P1[0], sd * P1[1], P1[2]))
    for s, n in ((1, 'grip_left'), (-1, 'grip_right')):
        a = rail_at(-0.77, s)
        b = (P1[0], s * P1[1], P1[2])
        d = cq.Vector(*b) - cq.Vector(*a)
        b2 = cq.Vector(*b) + d.normalized() * 0.01
        g = cyl(0.021, a, b2.toTuple()).cut(cyl(R_RAIL, a, b2.toTuple()))
        p[n] = g
    for s, n, r in ((1, 'leg_left', rl), (-1, 'leg_right', rr)):
        x, y, z = rail_at(-0.3, s)
        p[n] = tube(0.0125, 0.011, (x, y, 0.0), (x, y, z)).cut(r)
    for xb, n in ((-0.15, 'brace_rear'), (0.3, 'brace_front')):
        x, y, z = rail_at(xb)
        p[n] = tube(0.011, 0.0095, (x, -y - 0.02, z), (x, y + 0.02, z)).cut(rl).cut(rr)
    axle_line = ((AX_X, -0.075, AX_Z), (AX_X, 0.075, AX_Z))
    axle = cyl(R_AXLE, *axle_line)
    for s, n, r in ((1, 'bracket_left', rl), (-1, 'bracket_right', rr)):
        y0 = 0.058 if s > 0 else -0.066
        box = cq.Solid.makeBox(0.06, 0.008, 0.25 - 0.165, cq.Vector(AX_X - 0.03, y0, 0.165))
        p[n] = box.cut(r).cut(axle)
    p['axle'] = axle
    for s, n in ((1, 'nut_left'), (-1, 'nut_right')):
        y0, y1 = (0.066, 0.074) if s > 0 else (-0.066, -0.074)
        nut = cq.Workplane('XZ', origin=(0, 0, 0)).polygon(6, 0.026).extrude(-abs(y1 - y0)).val()
        nut = nut.translate(cq.Vector(AX_X, min(y0, y1), AX_Z))
        p[n] = nut.cut(axle)
    hub = tube(0.025, R_AXLE, (AX_X, -0.058, AX_Z), (AX_X, 0.058, AX_Z))
    web = tube(0.106, 0.025, (AX_X, -0.002, AX_Z), (AX_X, 0.002, AX_Z))
    band = tube(0.12, 0.105, (AX_X, -0.025, AX_Z), (AX_X, 0.025, AX_Z))
    p['wheel_rim'] = hub.fuse(web).fuse(band).clean()
    tyre = cq.Workplane('XZ', origin=(AX_X, 0.04, AX_Z)).circle(0.19).circle(0.12).extrude(0.08).edges('not %LINE').edges(cq.selectors.RadiusNthSelector(1)).fillet(0.03)
    p['tyre'] = tyre.val()
    b = -(P1[2] - P0[2]) / (P0[0] - P1[0]) * -1
    slope = (P1[2] - P0[2]) / (P1[0] - P0[0])
    phi = math.degrees(math.atan(-slope))
    tray = cq.Workplane('XY').rect(0.55, 0.42).workplane(offset=0.24).center(0.1, 0).rect(0.85, 0.66).loft(combine=True)
    tray = tray.edges('not(<Z or >Z)').fillet(0.05).faces('>Z').shell(-0.002)
    xc = 0.05
    _, _, za = rail_at(xc)
    zp = za + R_RAIL * math.sqrt(1 + slope * slope)
    t = tray.val().rotate(cq.Vector(0, 0, 0), cq.Vector(0, 1, 0), phi)
    p['tray'] = t.translate(cq.Vector(xc, 0, zp))
    return p
_P = None

def parts():
    global _P
    if _P is None:
        _P = build()
    return dict(_P)

def connections():
    c = [('rail_handle_left', 'brace_rear', 'weld'), ('rail_handle_right', 'brace_rear', 'weld'), ('rail_handle_left', 'brace_front', 'weld'), ('rail_handle_right', 'brace_front', 'weld'), ('rail_handle_left', 'leg_left', 'weld'), ('rail_handle_right', 'leg_right', 'weld'), ('rail_handle_left', 'bracket_left', 'bolt'), ('rail_handle_right', 'bracket_right', 'bolt'), ('rail_handle_left', 'grip_left', 'press_fit'), ('rail_handle_right', 'grip_right', 'press_fit'), ('bracket_left', 'axle', 'bolt'), ('bracket_right', 'axle', 'bolt'), ('axle', 'nut_left', 'thread'), ('axle', 'nut_right', 'thread'), ('nut_left', 'bracket_left', 'rest'), ('nut_right', 'bracket_right', 'rest'), ('axle', 'wheel_rim', 'pivot'), ('wheel_rim', 'tyre', 'press_fit'), ('tray', 'rail_handle_left', 'bolt'), ('tray', 'rail_handle_right', 'bolt')]
    return [{'a': a, 'b': b, 'kind': k} for a, b, k in c]

def materials():
    m = {n: 'steel' for n in parts()}
    m['tyre'] = 'rubber'
    m['grip_left'] = 'plastic'
    m['grip_right'] = 'plastic'
    return m
