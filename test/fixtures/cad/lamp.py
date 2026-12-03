import math
import cadquery as cq
V = cq.Vector
SQ3 = math.sqrt(3.0)

def cyl_y(r, x, z, y0, y1):
    return cq.Solid.makeCylinder(r, y1 - y0, V(x, y0, z), V(0, 1, 0))

def cyl_z(r, x, y, z0, z1):
    return cq.Solid.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))

def hex_y(af, x, z, y0, y1):
    return cq.Workplane('XZ', origin=(x, y1, z)).polygon(6, af * 2 / SQ3).extrude(y1 - y0).val()

def hex_z(af, x, y, z0, z1):
    return cq.Workplane('XY', origin=(x, y, z0)).polygon(6, af * 2 / SQ3).extrude(z1 - z0).val()

def plate_y(pts, y0, y1):
    return cq.Workplane('XZ', origin=(0, y1, 0)).polyline(pts).close().extrude(y1 - y0).val()

def stadium(a, b, w, y0, y1):
    ax, az = a
    bx, bz = b
    dx, dz = (bx - ax, bz - az)
    L = math.hypot(dx, dz)
    nx, nz = (-dz / L * w, dx / L * w)
    pts = [(ax + nx, az + nz), (bx + nx, bz + nz), (bx - nx, bz - nz), (ax - nx, az - nz)]
    s = plate_y(pts, y0, y1).fuse(cyl_y(w, ax, az, y0, y1)).fuse(cyl_y(w, bx, bz, y0, y1))
    return s.clean()

def washer(p, ro, ri, y0, y1):
    return cyl_y(ro, p[0], p[1], y0, y1).cut(cyl_y(ri, p[0], p[1], y0 - 0.001, y1 + 0.001))

def nut(p, af, ri, y0, y1):
    return hex_y(af, p[0], p[1], y0, y1).cut(cyl_y(ri, p[0], p[1], y0 - 0.001, y1 + 0.001))

def bolt(p, r, af, yh0, yh1, ytip):
    head = hex_y(af, p[0], p[1], yh0, yh1)
    return head.fuse(cyl_y(r, p[0], p[1], yh1, ytip)).clean()

def drill_y(solid, pts, r, y0=-1.0, y1=1.0):
    for x, z in pts:
        solid = solid.cut(cyl_y(r, x, z, y0, y1))
    return solid

def extension_spring(a, b, ys, rp, rw=0.0008, rc=0.0055, coil_len=0.08, pitch=0.0025):
    ax, az = a
    bx, bz = b
    dx, dz = (bx - ax, bz - az)
    L = math.hypot(dx, dz)
    R = rp + rw
    turns = int(round(coil_len / pitch))
    h = turns * pitch
    z0 = (L - h) / 2
    helix = cq.Wire.makeHelix(pitch, h, rc, center=V(0, 0, z0), dir=V(0, 0, 1))
    hs, he = (helix.startPoint(), helix.endPoint())
    tan = V(0, 2 * math.pi * rc, pitch).normalized()
    coil = cq.Solid.sweep(cq.Wire.makeCircle(rw, hs, tan), [], helix, True, True)
    pa, pb = (V(0, 0, R), V(0, 0, L - R))
    qa = V(0, rc, z0 + pitch / 4)
    qb = V(0, -rc, z0 + h - pitch / 4)
    parts = [coil, cq.Solid.makeTorus(R, rw, V(0, 0, 0), V(0, 1, 0)), cq.Solid.makeTorus(R, rw, V(0, 0, L), V(0, 1, 0))]
    for p, q in ((pa, qa), (pb, qb)):
        d = q - p
        parts.append(cq.Solid.makeCylinder(rw * 0.9, d.Length, p, d.normalized()))
    s = parts[0].fuse(*parts[1:]).clean()
    if len(s.Solids()) != 1:
        raise RuntimeError('spring fuse failed: %d solids' % len(s.Solids()))
    s = s.Solids()[0]
    theta = math.degrees(math.atan2(dx, dz))
    s = s.rotate(V(0, 0, 0), V(0, 1, 0), theta)
    return s.translate(V(ax, ys, az))

def fillet_path(pts, radii):
    edges = []
    cur = V(*pts[0])
    for i in range(1, len(pts) - 1):
        c = V(*pts[i])
        din = (c - V(*pts[i - 1])).normalized()
        dout = (V(*pts[i + 1]) - c).normalized()
        r = radii[i - 1]
        s, e = (c - din * r, c + dout * r)
        ctr = c + (dout - din) * r
        mid = ctr + (din - dout).normalized() * r
        edges.append(cq.Edge.makeLine(cur, s))
        edges.append(cq.Edge.makeThreePointArc(s, mid, e))
        cur = e
    edges.append(cq.Edge.makeLine(cur, V(*pts[-1])))
    return cq.Wire.assembleEdges(edges)
BASE_R, BASE_H = (0.11, 0.03)
P0 = (0.0, 0.065)
A1, L1 = (math.radians(70), 0.36)
A2, L2, TAIL = (math.radians(5), 0.36, 0.07)
u1 = (math.cos(A1), math.sin(A1))
u2 = (math.cos(A2), math.sin(A2))
P1 = (P0[0] + L1 * u1[0], P0[1] + L1 * u1[1])
P2 = (P1[0] + L2 * u2[0], P1[1] + L2 * u2[1])
T = (P1[0] - TAIL * u2[0], P1[1] - TAIL * u2[1])
Q = (P0[0] + 0.12 * u1[0], P0[1] + 0.12 * u1[1])
S = (P0[0] + 0.22 * u1[0], P0[1] + 0.22 * u1[1])
R_ = (-0.035, 0.045)
PIN_R = 0.0025
BOLT_R = 0.003
HBOLT_R = 0.0025
SPRING_Y = 0.03
SHADE_Y = 0.023
CX = P2[0] - 0.014
ZTOP = P2[1] - 0.06
CAP_T = 0.0008
SOCK_H = 0.045
ZSB = ZTOP - CAP_T - SOCK_H

def parts():
    p = {}
    base = cyl_z(BASE_R, 0, 0, 0, BASE_H)
    base = base.fuse(cq.Solid.makeTorus(BASE_R - 0.004, 0.004, V(0, 0, BASE_H - 0.004)))
    for y0, y1 in ((-0.013, -0.007), (0.007, 0.013)):
        cheek = plate_y([(-0.045, BASE_H - 0.002), (0.016, BASE_H - 0.002), (0.016, P0[1]), (-0.016, P0[1]), (-0.016, 0.055), (-0.045, 0.055)], y0, y1)
        cheek = cheek.fuse(cyl_y(0.016, P0[0], P0[1], y0, y1))
        base = base.fuse(cheek)
    base = base.clean()
    base = drill_y(base, [P0], BOLT_R)
    base = drill_y(base, [R_], PIN_R, -0.02, 0.0)
    p['base'] = base
    la = stadium(P0, P1, 0.008, -0.006, 0.006)
    la = drill_y(la, [P0, P1], BOLT_R)
    la = drill_y(la, [Q, S], PIN_R)
    p['lower_arm'] = la
    ua = stadium(T, P2, 0.007, 0.007, 0.019)
    ua = drill_y(ua, [P1], BOLT_R)
    ua = drill_y(ua, [P2], HBOLT_R)
    ua = drill_y(ua, [T], PIN_R)
    p['upper_arm'] = ua
    p['base_bolt'] = bolt(P0, BOLT_R, 0.01, -0.0185, -0.0145, 0.022)
    p['base_washer_a'] = washer(P0, 0.0065, BOLT_R, -0.0145, -0.013)
    p['base_thrust_a'] = washer(P0, 0.0065, BOLT_R, -0.007, -0.006)
    p['base_thrust_b'] = washer(P0, 0.0065, BOLT_R, 0.006, 0.007)
    p['base_washer_b'] = washer(P0, 0.0065, BOLT_R, 0.013, 0.0145)
    p['base_nut'] = nut(P0, 0.01, BOLT_R, 0.0145, 0.0195)
    p['elbow_bolt'] = bolt(P1, BOLT_R, 0.01, -0.0115, -0.0075, 0.027)
    p['elbow_washer_a'] = washer(P1, 0.0065, BOLT_R, -0.0075, -0.006)
    p['elbow_thrust'] = washer(P1, 0.0065, BOLT_R, 0.006, 0.007)
    p['elbow_washer_b'] = washer(P1, 0.0065, BOLT_R, 0.019, 0.0205)
    p['elbow_nut'] = nut(P1, 0.01, BOLT_R, 0.0205, 0.0255)
    p['head_bolt'] = bolt(P2, HBOLT_R, 0.008, 0.0015, 0.0055, 0.033)
    p['head_washer_a'] = washer(P2, 0.0055, HBOLT_R, 0.0055, 0.007)
    p['head_washer_b'] = washer(P2, 0.0055, HBOLT_R, 0.019, 0.02)
    p['head_washer_c'] = washer(P2, 0.0055, HBOLT_R, 0.026, 0.0275)
    p['head_nut'] = nut(P2, 0.008, HBOLT_R, 0.0275, 0.0315)
    p['pin_base'] = cyl_y(PIN_R, R_[0], R_[1], -0.034, -0.007)
    p['pin_lower_s'] = cyl_y(PIN_R, S[0], S[1], -0.034, 0.006)
    p['pin_lower_q'] = cyl_y(PIN_R, Q[0], Q[1], -0.006, 0.034)
    p['pin_upper_t'] = cyl_y(PIN_R, T[0], T[1], 0.007, 0.034)
    p['spring_lower'] = extension_spring(R_, S, -SPRING_Y, PIN_R)
    p['spring_upper'] = extension_spring(T, Q, SPRING_Y, PIN_R)
    zb = ZTOP - 0.16
    outer = cyl_z(0.02, CX, SHADE_Y, ZTOP - 0.03, ZTOP).fuse(cq.Solid.makeCone(0.085, 0.02, 0.13, V(CX, SHADE_Y, zb), V(0, 0, 1)))
    inner = cyl_z(0.0192, CX, SHADE_Y, ZTOP - 0.0302, ZTOP - CAP_T).fuse(cq.Solid.makeCone(0.0852, 0.0192, 0.132, V(CX, SHADE_Y, zb - 0.002), V(0, 0, 1)))
    shade = outer.cut(inner).cut(cyl_z(0.005, CX, SHADE_Y, ZTOP - 0.01, ZTOP + 0.01))
    p['shade'] = shade.clean()
    p['head_bracket'] = drill_y(plate_y([(P2[0] - 0.005, ZTOP), (P2[0] + 0.005, ZTOP), (P2[0] + 0.005, P2[1] + 0.007), (P2[0] - 0.005, P2[1] + 0.007)], 0.02, 0.026), [P2], HBOLT_R)
    sock = cyl_z(0.016, CX, SHADE_Y, ZSB, ZTOP - CAP_T).fuse(cyl_z(0.005, CX, SHADE_Y, ZTOP - CAP_T, ZTOP + 0.012))
    sock = sock.cut(cyl_z(0.0135, CX, SHADE_Y, ZSB - 0.001, ZSB + 0.03))
    sock = sock.cut(cyl_z(0.003, CX, SHADE_Y, ZSB + 0.02, ZTOP + 0.02))
    p['socket'] = sock.clean()
    p['socket_nut'] = hex_z(0.014, CX, SHADE_Y, ZTOP, ZTOP + 0.004).cut(cyl_z(0.005, CX, SHADE_Y, ZTOP - 0.01, ZTOP + 0.01))
    bulb = cyl_z(0.0135, CX, SHADE_Y, ZSB - 0.004, ZSB + 0.024)
    bulb = bulb.fuse(cyl_z(0.012, CX, SHADE_Y, ZSB - 0.008, ZSB - 0.004 + 0.0001))
    gc = ZSB - 0.008 - 0.028
    bulb = bulb.fuse(cq.Solid.makeSphere(0.03, V(CX, SHADE_Y, gc), angleDegrees1=-90, angleDegrees2=90))
    bulb = bulb.cut(cq.Solid.makeSphere(0.0294, V(CX, SHADE_Y, gc), angleDegrees1=-90, angleDegrees2=90))
    p['bulb'] = bulb.clean()
    cr = 0.003
    path = fillet_path([(CX, SHADE_Y, ZTOP + 0.004), (CX, SHADE_Y, ZTOP + 0.04), (CX, 0.16, ZTOP + 0.04), (CX, 0.16, cr), (-0.4, 0.16, cr)], [0.015, 0.015, 0.03])
    prof = cq.Wire.makeCircle(cr, V(CX, SHADE_Y, ZTOP + 0.004), V(0, 0, 1))
    p['cable'] = cq.Solid.sweep(prof, [], path, makeSolid=True, isFrenet=False, transitionMode='right')
    return p
CONN = [('base_bolt', 'base_washer_a', 'bolt'), ('base_bolt', 'base', 'bolt'), ('base_bolt', 'base_thrust_a', 'bolt'), ('base_bolt', 'base_thrust_b', 'bolt'), ('base_bolt', 'lower_arm', 'pivot'), ('base_bolt', 'base_washer_b', 'bolt'), ('base_bolt', 'base_nut', 'thread'), ('base_washer_a', 'base', 'bolt'), ('base_washer_b', 'base', 'bolt'), ('base_nut', 'base_washer_b', 'bolt'), ('base_thrust_a', 'base', 'pivot'), ('base_thrust_b', 'base', 'pivot'), ('base_thrust_a', 'lower_arm', 'pivot'), ('base_thrust_b', 'lower_arm', 'pivot'), ('elbow_bolt', 'elbow_washer_a', 'bolt'), ('elbow_bolt', 'lower_arm', 'pivot'), ('elbow_bolt', 'elbow_thrust', 'bolt'), ('elbow_bolt', 'upper_arm', 'pivot'), ('elbow_bolt', 'elbow_washer_b', 'bolt'), ('elbow_bolt', 'elbow_nut', 'thread'), ('elbow_washer_a', 'lower_arm', 'pivot'), ('elbow_thrust', 'lower_arm', 'pivot'), ('elbow_thrust', 'upper_arm', 'pivot'), ('elbow_washer_b', 'upper_arm', 'pivot'), ('elbow_nut', 'elbow_washer_b', 'bolt'), ('head_bolt', 'head_washer_a', 'bolt'), ('head_bolt', 'upper_arm', 'pivot'), ('head_bolt', 'head_washer_b', 'bolt'), ('head_bolt', 'head_bracket', 'pivot'), ('head_bolt', 'head_washer_c', 'bolt'), ('head_bolt', 'head_nut', 'thread'), ('head_washer_a', 'upper_arm', 'pivot'), ('head_washer_b', 'upper_arm', 'pivot'), ('head_washer_b', 'head_bracket', 'pivot'), ('head_washer_c', 'head_bracket', 'bolt'), ('head_nut', 'head_washer_c', 'bolt'), ('pin_base', 'base', 'press_fit'), ('pin_lower_s', 'lower_arm', 'press_fit'), ('pin_lower_q', 'lower_arm', 'press_fit'), ('pin_upper_t', 'upper_arm', 'press_fit'), ('spring_lower', 'pin_base', 'hinge'), ('spring_lower', 'pin_lower_s', 'hinge'), ('spring_upper', 'pin_upper_t', 'hinge'), ('spring_upper', 'pin_lower_q', 'hinge'), ('head_bracket', 'shade', 'weld'), ('socket', 'shade', 'thread'), ('socket_nut', 'socket', 'thread'), ('socket_nut', 'shade', 'thread'), ('bulb', 'socket', 'thread'), ('cable', 'socket', 'press_fit')]

def connections():
    return [{'a': a, 'b': b, 'kind': k} for a, b, k in CONN]

def materials():
    m = {name: 'steel' for name in parts()}
    m.update({'base': 'iron', 'shade': 'aluminium', 'bulb': 'glass', 'socket': 'plastic', 'cable': 'plastic', 'lower_arm': 'aluminium', 'upper_arm': 'aluminium', 'base_thrust_a': 'plastic', 'base_thrust_b': 'plastic', 'elbow_thrust': 'plastic'})
    return m

def colors():
    return {'shade': [0.02, 0.12, 0.08], 'base': [0.02, 0.12, 0.08]}
