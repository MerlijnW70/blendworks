import math
import cadquery as cq
from cadquery import Vector as V
TILT = 5.0

def rod(p1, p2, r):
    a, b = (V(*p1), V(*p2))
    d = b - a
    return cq.Solid.makeCylinder(r, d.Length, a, d.normalized())

def ycyl(x, z, y0, y1, r):
    return cq.Solid.makeCylinder(r, y1 - y0, V(x, y0, z), V(0, 1, 0))

def sphere(p, r):
    return cq.Solid.makeSphere(r, V(*p), angleDegrees1=-90, angleDegrees2=90)

def box_c(center, size, xdir=(1, 0, 0), normal=(0, 0, 1)):
    pl = cq.Plane(origin=center, xDir=xdir, normal=normal)
    return cq.Workplane(pl).box(*size).val()

def xzprism(pts, y0, y1):
    pl = cq.Plane(origin=(0, y1, 0), xDir=(1, 0, 0), normal=(0, -1, 0))
    return cq.Workplane(pl).polyline(pts).close().extrude(y1 - y0).val()

def single(s, name=''):
    sol = s.Solids()
    if len(sol) == 1:
        return sol[0]
    if len(sol) > 1:
        sol = sorted(sol, key=lambda x: -x.Volume())
        return sol[0]
    return s

def union(*shapes):
    out = shapes[0]
    for s in shapes[1:]:
        out = out.fuse(s)
    return single(out.clean())

def fit(guest, *hosts):
    for h in hosts:
        guest = guest.cut(h)
    return single(guest.clean())

def add(a, b, s=1.0):
    return (a[0] + s * b[0], a[1] + s * b[1])

def p3(xz, y=0.0):
    return (xz[0], y, xz[1])

def unit(a):
    l = math.hypot(*a)
    return (a[0] / l, a[1] / l)

def hull(pts):
    pts = sorted(set(pts))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = ([], [])
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]

def circ_pts(c, r, n=144, outside=True):
    rr = r / math.cos(math.pi / n) if outside else r
    return [(c[0] + rr * math.cos(2 * math.pi * (i + 0.5) / n), c[1] + rr * math.sin(2 * math.pi * (i + 0.5) / n)) for i in range(n)]
RA = (0.0, 0.35)
FA = (1.08, 0.35)
BB = (0.43, 0.28)
US = (-math.cos(math.radians(72)), math.sin(math.radians(72)))
HA = math.radians(71)
UH = (-math.cos(HA), math.sin(HA))
NP = (math.sin(HA), math.cos(HA))
RAKE = 0.045
A0 = add(FA, NP, -RAKE)
C = add(A0, UH, 0.4)
HT = add(C, UH, 0.15)
ST = add(BB, US, 0.56)
UH3 = (UH[0], 0, UH[1])
NP3 = (NP[0], 0, NP[1])
CHAIN_Y = (0.045, 0.0495)

def build_frame():
    parts = [rod(p3(C), p3(HT), 0.019), rod(p3(BB), p3(ST), 0.0159), rod(p3(add(BB, US, 0.52)), p3(add(C, UH, 0.12)), 0.0143), rod(p3(BB), p3(add(C, UH, 0.04)), 0.0175), ycyl(BB[0], BB[1], -0.034, 0.034, 0.021)]
    for s in (-1, 1):
        parts.append(rod((BB[0], s * 0.025, BB[1]), (0.025, s * 0.065, RA[1]), 0.011))
        T = add(BB, US, 0.5)
        dr = unit((T[0] - RA[0], T[1] - RA[1]))
        D, K = (add(RA, dr, 0.025), add(RA, dr, 0.44))
        parts.append(rod(p3(D, s * 0.065), p3(K, s * 0.03), 0.008))
        parts.append(sphere(p3(K, s * 0.03), 0.008))
        parts.append(rod(p3(K, s * 0.03), p3(T, s * 0.01), 0.008))
        parts.append(box_c((0.01, s * 0.065, RA[1]), (0.05, 0.006, 0.05)))
    T = add(BB, US, 0.5)
    dr = unit((T[0] - RA[0], T[1] - RA[1]))
    Bp = add(RA, dr, 0.3725)
    yb = 0.065 - 0.035 * (0.3725 - 0.025) / 0.415
    parts.append(rod(p3(Bp, -yb), p3(Bp, yb), 0.006))
    f = union(*parts)
    f = f.cut(ycyl(BB[0], BB[1], -0.05, 0.05, 0.01))
    f = f.cut(rod(p3(add(C, UH, -0.01)), p3(add(HT, UH, 0.01)), 0.0143))
    f = f.cut(rod(p3(add(ST, US, -0.1)), p3(add(ST, US, 0.01)), 0.0136))
    return single(f.clean())

def build_fork():
    crown = box_c(p3(add(add(C, UH, -0.015), NP, 0.02)), (0.11, 0.11, 0.03), xdir=NP3, normal=UH3)
    steerer = rod(p3(add(C, UH, -0.01)), p3(add(HT, UH, 0.045)), 0.0143)
    parts = [crown, steerer]
    for s in (-1, 1):
        parts.append(rod(p3(add(C, UH, -0.02), s * 0.042), p3(add(FA, UH, 0.02), s * 0.047), 0.011))
        parts.append(box_c((FA[0], s * 0.047, FA[1] + 0.005), (0.045, 0.006, 0.05)))
    return union(*parts)

def build_wheel(c, flange_y, axle_half, body, body_r, prefix, out):
    hub = union(ycyl(c[0], c[1], body[0], body[1], body_r), ycyl(c[0], c[1], flange_y - 0.0015, flange_y + 0.0015, 0.03), ycyl(c[0], c[1], -flange_y - 0.0015, -flange_y + 0.0015, 0.03), ycyl(c[0], c[1], -axle_half, axle_half, 0.005))
    rim = ycyl(c[0], c[1], -0.011, 0.011, 0.311).cut(ycyl(c[0], c[1], -0.012, 0.012, 0.29))
    rim = single(rim)
    tyre = cq.Solid.makeTorus(0.33, 0.0205, V(c[0], 0, c[1]), V(0, 1, 0))
    tyre = fit(tyre, rim)
    out[prefix + '_hub'] = hub
    out[prefix + '_rim'] = rim
    out[prefix + '_tyre'] = tyre
    n = 32
    for i in range(n):
        a = 2 * math.pi * i / n
        s = 1 if i % 2 else -1
        ca, sa = (math.cos(a), math.sin(a))
        sp = rod((c[0] + 0.024 * ca, s * flange_y, c[1] + 0.024 * sa), (c[0] + 0.3 * ca, 0.0, c[1] + 0.3 * sa), 0.0011)
        out['%s_spoke_%02d' % (prefix, i)] = fit(sp, hub, rim)
    return (hub, rim)

def guard(c, r_in, r_out, a0, a1):
    ring = ycyl(c[0], c[1], -0.025, 0.025, r_out).cut(ycyl(c[0], c[1], -0.03, 0.03, r_in))
    pts = [c] + [(c[0] + math.cos(math.radians(a0 + (a1 - a0) * k / 40)), c[1] + math.sin(math.radians(a0 + (a1 - a0) * k / 40))) for k in range(41)]
    sector = xzprism(pts, -0.05, 0.05)
    return single(ring.intersect(sector))

def crank_arm(ang, y0, y1):
    d = (math.cos(math.radians(ang)), math.sin(math.radians(ang)))
    ctr = add(BB, d, 0.085)
    return (box_c(p3(ctr, (y0 + y1) / 2), (0.21, 0.03, abs(y1 - y0)), xdir=(d[0], 0, d[1]), normal=(0, 1, 0)), add(BB, d, 0.17))

def pedal(end, side):
    s = side
    spindle = ycyl(end[0], end[1], min(s * 0.0615, s * 0.08), max(s * 0.0615, s * 0.08), 0.006)
    body = box_c((end[0], s * 0.13, end[1]), (0.09, 0.1, 0.025))
    return union(spindle, body)

def build_upright():
    out = {}
    frame = build_frame()
    fork = build_fork()
    out['frame'] = frame
    out['fork'] = fork
    top = add(HT, UH, 0.045)
    B = (0.9, 0.95)
    stem = union(rod(p3(HT), p3(top), 0.021), rod(p3(add(HT, UH, 0.0225)), p3(B), 0.013), ycyl(B[0], B[1], -0.025, 0.025, 0.018))
    stem = stem.cut(rod(p3(add(HT, UH, -0.01)), p3(add(top, UH, 0.01)), 0.0143))
    stem = single(stem.cut(ycyl(B[0], B[1], -0.05, 0.05, 0.011)).clean())
    out['stem'] = stem
    pts = [(0.74, -0.31, 0.99), (0.84, -0.27, 0.975), (0.9, -0.15, 0.95), (0.9, 0.15, 0.95), (0.84, 0.27, 0.975), (0.74, 0.31, 0.99)]
    bar = [rod(pts[i], pts[i + 1], 0.011) for i in range(len(pts) - 1)]
    bar += [sphere(p, 0.011) for p in pts[1:-1]]
    handlebar = union(*bar)
    out['handlebar'] = handlebar
    for nm, a, b in (('grip_l', pts[0], pts[1]), ('grip_r', pts[-1], pts[-2])):
        d = V(*b) - V(*a)
        e = V(*a) + d.normalized() * 0.1
        out[nm] = fit(rod(a, (e.x, e.y, e.z), 0.016), handlebar)
    ztop = ST[1] + 0.2 * US[1]
    post = rod(p3(add(ST, US, -0.09)), p3(add(ST, US, 0.22)), 0.0136)
    post = single(post.cut(box_c((0.2, 0, ztop + 0.5), (1, 1, 1))))
    out['seatpost'] = post
    xt = ST[0] + 0.2 * US[0]
    sp = [(0.16, 0), (0.1, 0.035), (0.0, 0.06), (-0.07, 0.1), (-0.11, 0.07), (-0.12, 0), (-0.11, -0.07), (-0.07, -0.1), (0.0, -0.06), (0.1, -0.035)]
    sp = [(x + xt + 0.01, y) for x, y in sp]
    sad = cq.Workplane('XY', origin=(0, 0, ztop)).spline(sp, periodic=True).close().extrude(0.05)
    try:
        sad = sad.faces('>Z').edges().fillet(0.018)
    except Exception:
        pass
    out['saddle'] = single(sad.val())
    fhub, frim = build_wheel(FA, 0.03, 0.044, (-0.033, 0.033), 0.018, 'front', out)
    rhub, rrim = build_wheel(RA, 0.035, 0.062, (-0.04, 0.0465), 0.02, 'rear', out)
    out['bb_axle'] = ycyl(BB[0], BB[1], -0.0495, 0.0495, 0.01)
    out['chainring'] = single(ycyl(BB[0], BB[1], 0.0465, 0.0495, 0.09).cut(ycyl(BB[0], BB[1], 0.04, 0.06, 0.06)))
    out['sprocket'] = fit(ycyl(RA[0], RA[1], 0.0465, 0.0495, 0.04), rhub)
    inner = hull(circ_pts(BB, 0.09) + circ_pts(RA, 0.04))
    outer = hull(circ_pts(BB, 0.096) + circ_pts(RA, 0.046))
    out['chain'] = single(xzprism(outer, *CHAIN_Y).cut(xzprism(inner, CHAIN_Y[0] - 0.01, CHAIN_Y[1] + 0.01)))
    cr, end_r = crank_arm(-30, 0.0495, 0.0615)
    cl, end_l = crank_arm(150, -0.0615, -0.0495)
    out['crank_r'] = cr
    out['crank_l'] = cl
    out['pedal_r'] = pedal(end_r, 1)
    out['pedal_l'] = pedal(end_l, -1)
    out['front_mudguard'] = fit(guard(FA, 0.369, 0.3705, 20, 190), fork)
    out['rear_mudguard'] = fit(guard(RA, 0.3655, 0.367, 30, 200), frame)
    t = (BB[0] - 0.37) / (BB[0] - 0.025)
    cy = -(0.025 + 0.04 * t)
    cz = BB[1] + (RA[1] - BB[1]) * t
    clamp = box_c((0.37, cy, cz - 0.009), (0.04, 0.028, 0.018))
    out['kickstand_clamp'] = fit(clamp, frame)
    return (out, (0.37, cy, cz - 0.018))
_CACHE = {}

def parts():
    if 'p' in _CACHE:
        return dict(_CACHE['p'])
    up, kp = build_upright()
    th = math.radians(TILT)
    shift = -(0.02 * math.cos(th) - 0.0205)
    out = {}
    for k, s in up.items():
        out[k] = s.rotate(V(0, 0, 0), V(1, 0, 0), TILT).translate(V(0, 0, shift))
    P = V(*kp)
    P = V(P.x, P.y * math.cos(th) - P.z * math.sin(th), P.y * math.sin(th) + P.z * math.cos(th) + shift)
    F = (0.27, P.y - 0.17, 0.009)
    leg = rod((P.x, P.y, P.z), F, 0.009)
    pad = cq.Solid.makeCylinder(0.022, 0.009, V(F[0], F[1], 0), V(0, 0, 1))
    kick = union(leg, pad)
    out['kickstand'] = fit(kick, out['kickstand_clamp'])
    _CACHE['p'] = out
    return dict(out)

def connections():
    c = [{'a': 'fork', 'b': 'frame', 'kind': 'pivot'}, {'a': 'stem', 'b': 'fork', 'kind': 'bolt'}, {'a': 'handlebar', 'b': 'stem', 'kind': 'bolt'}, {'a': 'grip_l', 'b': 'handlebar', 'kind': 'press_fit'}, {'a': 'grip_r', 'b': 'handlebar', 'kind': 'press_fit'}, {'a': 'seatpost', 'b': 'frame', 'kind': 'bolt'}, {'a': 'saddle', 'b': 'seatpost', 'kind': 'bolt'}, {'a': 'front_hub', 'b': 'fork', 'kind': 'bolt'}, {'a': 'rear_hub', 'b': 'frame', 'kind': 'bolt'}, {'a': 'front_tyre', 'b': 'front_rim', 'kind': 'press_fit'}, {'a': 'rear_tyre', 'b': 'rear_rim', 'kind': 'press_fit'}, {'a': 'bb_axle', 'b': 'frame', 'kind': 'pivot'}, {'a': 'crank_r', 'b': 'bb_axle', 'kind': 'press_fit'}, {'a': 'crank_l', 'b': 'bb_axle', 'kind': 'press_fit'}, {'a': 'pedal_r', 'b': 'crank_r', 'kind': 'thread'}, {'a': 'pedal_l', 'b': 'crank_l', 'kind': 'thread'}, {'a': 'chainring', 'b': 'crank_r', 'kind': 'bolt'}, {'a': 'sprocket', 'b': 'rear_hub', 'kind': 'thread'}, {'a': 'chain', 'b': 'chainring', 'kind': 'rest'}, {'a': 'chain', 'b': 'sprocket', 'kind': 'rest'}, {'a': 'front_mudguard', 'b': 'fork', 'kind': 'bolt'}, {'a': 'rear_mudguard', 'b': 'frame', 'kind': 'bolt'}, {'a': 'kickstand_clamp', 'b': 'frame', 'kind': 'bolt'}, {'a': 'kickstand', 'b': 'kickstand_clamp', 'kind': 'pivot'}]
    for w in ('front', 'rear'):
        for i in range(32):
            s = '%s_spoke_%02d' % (w, i)
            c.append({'a': s, 'b': w + '_hub', 'kind': 'press_fit'})
            c.append({'a': s, 'b': w + '_rim', 'kind': 'thread'})
    return c

def materials():
    m = {'frame': 'steel', 'fork': 'steel', 'stem': 'aluminium', 'handlebar': 'steel', 'grip_l': 'rubber', 'grip_r': 'rubber', 'seatpost': 'steel', 'saddle': 'leather', 'front_hub': 'aluminium', 'rear_hub': 'aluminium', 'front_rim': 'aluminium', 'rear_rim': 'aluminium', 'front_tyre': 'rubber', 'rear_tyre': 'rubber', 'bb_axle': 'steel', 'chainring': 'aluminium', 'sprocket': 'steel', 'chain': 'steel', 'crank_r': 'aluminium', 'crank_l': 'aluminium', 'pedal_r': 'plastic', 'pedal_l': 'plastic', 'front_mudguard': 'plastic', 'rear_mudguard': 'plastic', 'kickstand_clamp': 'steel', 'kickstand': 'aluminium'}
    for w in ('front', 'rear'):
        for i in range(32):
            m['%s_spoke_%02d' % (w, i)] = 'stainless'
    return m
if __name__ == '__main__':
    p = parts()
    for k, s in p.items():
        print(k, s.isValid(), len(s.Solids()), round(s.Volume() * 1000000.0, 2))
