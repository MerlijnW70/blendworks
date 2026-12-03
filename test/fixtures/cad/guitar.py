import math
import numpy as np
import cadquery as cq
H0 = 0.12
L = 0.5
SCALE = 0.645
Y_NUT = 0.88
Y_SADDLE = Y_NUT + 0.0055 - SCALE
Z_TOP = 0.05
T_PLATE = 0.003
T_SIDE = 0.0025
R_STR = 0.0005

def pchip(xs, ys, xq):
    xs, ys = (np.asarray(xs, float), np.asarray(ys, float))
    h = np.diff(xs)
    d = np.diff(ys) / h
    m = np.zeros_like(ys)
    for k in range(1, len(xs) - 1):
        if d[k - 1] * d[k] > 0:
            w1, w2 = (2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1])
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
    m[0], m[-1] = (d[0], d[-1])
    out = []
    for x in np.atleast_1d(xq):
        k = min(max(np.searchsorted(xs, x) - 1, 0), len(xs) - 2)
        t = (x - xs[k]) / h[k]
        h00 = 2 * t ** 3 - 3 * t ** 2 + 1
        h10 = t ** 3 - 2 * t ** 2 + t
        h01 = -2 * t ** 3 + 3 * t ** 2
        h11 = t ** 3 - t ** 2
        out.append(h00 * ys[k] + h10 * h[k] * m[k] + h01 * ys[k + 1] + h11 * h[k] * m[k + 1])
    return np.array(out)
HW_S = [0.0, 0.04, 0.12, 0.25, 0.38, 0.5, 0.58, 0.68, 0.8, 0.9, 0.96, 1.0]
HW_V = [0.09, 0.16, 0.193, 0.198, 0.18, 0.15, 0.138, 0.145, 0.14, 0.115, 0.08, 0.035]

def body_outline():
    ys = np.linspace(0.0, L, 81)
    hw = pchip(np.array(HW_S) * L, HW_V, ys)
    right = [(float(w), float(y)) for w, y in zip(hw, ys)]
    left = [(-float(w), float(y)) for w, y in zip(hw[::-1], ys[::-1])]
    return right + left

def plate(pts, z0, t):
    return cq.Workplane('XY', origin=(0, 0, z0)).polyline(pts).close().extrude(t)

def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane('XY').box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))

def cyl(r, p, q):
    p, q = (cq.Vector(*p), cq.Vector(*q))
    d = q - p
    return cq.Workplane('XY').add(cq.Solid.makeCylinder(r, d.Length, p, d.normalized()))

def rod(r, pts):
    w = None
    for a, b in zip(pts[:-1], pts[1:]):
        s = cyl(r, a, b)
        w = s if w is None else w.union(s)
    for p in pts[1:-1]:
        w = w.union(cq.Workplane('XY').add(cq.Solid.makeSphere(r * 1.02, cq.Vector(*p))))
    return w

def bend_over(a, b, cy, cz, rc, x):
    ny, nz = (0.0, 1.0)
    for _ in range(20):
        py, pz = (cy + (rc + R_STR) * ny, cz + (rc + R_STR) * nz)
        ua = np.array([a[1] - py, a[2] - pz])
        ua /= np.linalg.norm(ua)
        ub = np.array([b[1] - py, b[2] - pz])
        ub /= np.linalg.norm(ub)
        n = -(ua + ub)
        n /= np.linalg.norm(n)
        ny, nz = n
    return (x, cy + (rc + R_STR) * ny, cz + (rc + R_STR) * nz)

def lerp(a, b, t):
    return a + (b - a) * t

def neck_hw(y):
    return lerp(0.028, 0.022, (y - L) / (0.885 - L))

def fb_hw(y):
    return lerp(0.0285, 0.022, (y - 0.43) / (Y_NUT - 0.43))

def guitar_local():
    p = {}
    out = body_outline()
    outer = cq.Workplane('XY').polyline(out).close()
    ring_outer = cq.Workplane('XY', origin=(0, 0, -Z_TOP + T_PLATE)).polyline(out).close().extrude(2 * (Z_TOP - T_PLATE))
    ring_inner = cq.Workplane('XY', origin=(0, 0, -Z_TOP + T_PLATE)).polyline(out).close().offset2D(-T_SIDE, 'intersection').extrude(2 * (Z_TOP - T_PLATE))
    p['sides'] = ring_outer.cut(ring_inner)
    hole_y = 0.37
    top = plate(out, Z_TOP - T_PLATE, T_PLATE)
    top = top.cut(cyl(0.05, (0, hole_y, Z_TOP - 0.01), (0, hole_y, Z_TOP + 0.01)))
    p['top'] = top
    p['back'] = plate(out, -Z_TOP, T_PLATE)
    y_hs = 0.885
    neck = plate([(-neck_hw(L), L), (neck_hw(L), L), (neck_hw(y_hs), y_hs), (-neck_hw(y_hs), y_hs)], 0.025, Z_TOP - 0.025)
    heel = plate([(-neck_hw(L), L), (neck_hw(L), L), (neck_hw(0.56), 0.56), (-neck_hw(0.56), 0.56)], -0.035, 0.06)
    head = plate([(-0.036, y_hs), (0.036, y_hs), (0.042, 1.07), (-0.042, 1.07)], 0.035, 0.015)
    neck = neck.union(heel).union(head)
    posts = []
    for side in (-1, 1):
        for i, yp in enumerate((0.93, 0.975, 1.02)):
            posts.append((side, i, 0.03 * side, yp))
    for side, i, xp, yp in posts:
        neck = neck.cut(cyl(0.003, (xp, yp, 0.03), (xp, yp, 0.055)))
    p['neck'] = neck
    p['fretboard'] = plate([(-fb_hw(0.43), 0.43), (fb_hw(0.43), 0.43), (fb_hw(Y_NUT), Y_NUT), (-fb_hw(Y_NUT), Y_NUT)], Z_TOP, 0.006)
    for n in range(1, 21):
        yf = Y_NUT - SCALE * (1 - 2 ** (-n / 12.0))
        w = fb_hw(yf) - 0.0005
        p[f'fret_{n:02d}'] = box(-w, w, yf - 0.001, yf + 0.001, Z_TOP + 0.006, Z_TOP + 0.0075)
    p['nut'] = box(-0.022, 0.022, Y_NUT, 0.885, Z_TOP, 0.059).union(cyl(0.0025, (-0.022, 0.8825, 0.059), (0.022, 0.8825, 0.059)))
    y_pin = 0.222
    xs_saddle = [-0.02625, -0.01575, -0.00525, 0.00525, 0.01575, 0.02625]
    bridge = box(-0.075, 0.075, 0.205, 0.25, Z_TOP, 0.059)
    for xp in xs_saddle:
        bridge = bridge.cut(cyl(0.0025, (xp, y_pin, Z_TOP - 0.001), (xp, y_pin, 0.06)))
    p['bridge'] = bridge
    p['saddle'] = box(-0.036, 0.036, 0.234, 0.237, 0.059, 0.0605).union(cyl(0.0015, (-0.036, 0.2355, 0.0605), (0.036, 0.2355, 0.0605)))
    for k, xp in enumerate(xs_saddle):
        pin = cyl(0.0025, (xp, y_pin, Z_TOP), (xp, y_pin, 0.059)).union(cyl(0.0035, (xp, y_pin, 0.059), (xp, y_pin, 0.0625)))
        p[f'pin_{k + 1}'] = pin
    for side, i, xp, yp in posts:
        s = side
        t = cyl(0.003, (xp, yp, 0.02), (xp, yp, 0.064))
        hx0, hx1 = sorted((0.02 * s, 0.04 * s))
        t = t.union(box(hx0, hx1, yp - 0.008, yp + 0.008, 0.02, 0.035))
        t = t.union(cyl(0.0025, (0.04 * s, yp, 0.0275), (0.05 * s, yp, 0.0275)))
        bx0, bx1 = sorted((0.05 * s, 0.068 * s))
        t = t.union(box(bx0, bx1, yp - 0.009, yp + 0.009, 0.0215, 0.0335))
        p[f"tuner_{'LR'[side > 0]}{i + 1}"] = t
    xs_nut = [-0.018, -0.0108, -0.0036, 0.0036, 0.0108, 0.018]
    names = ['E6', 'A5', 'D4', 'G3', 'B2', 'E1']
    post_of = [(-1, 2), (-1, 1), (-1, 0), (1, 0), (1, 1), (1, 2)]
    zpost = [0.054, 0.056, 0.058]
    for k in range(6):
        side, i = post_of[k]
        yp = (0.93, 0.975, 1.02)[i]
        xa = 0.03 * side - side * (0.003 + R_STR)
        start = (xs_saddle[k], y_pin + 0.0035 + R_STR, 0.059 + R_STR)
        end = (xa, yp, zpost[i])
        nut_p = (xs_nut[k], 0.8825, 0.0617)
        sad_p = bend_over(start, nut_p, 0.2355, 0.0605, 0.0015, xs_saddle[k])
        nut_p = bend_over(sad_p, end, 0.8825, 0.059, 0.0025, xs_nut[k])
        pts = [start, sad_p, nut_p, end]
        p[f'string_{names[k]}'] = rod(R_STR, pts)
    return p

def to_world(w):
    s = w.val() if isinstance(w, cq.Workplane) else w
    if isinstance(w, cq.Workplane) and len(w.vals()) > 1:
        s = cq.Compound.makeCompound(w.vals())
    return s.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 90).translate(cq.Vector(0, 0, H0))
XS = 0.23
R_LEG = 0.0095
Z_APEX = 0.8
Y_APEX = 0.1
FRONT_FOOT = (-0.2, 0.01)
REAR_FOOT = (0.4, 0.01)

def stand():
    p = {}
    bar = cyl(R_LEG, (-XS - R_LEG, Y_APEX, Z_APEX), (XS + R_LEG, Y_APEX, Z_APEX))
    p['stand_top_bar'] = bar
    feet = {}
    for s, tag in ((-1, 'L'), (1, 'R')):
        x = XS * s
        for which, (yf, zf) in (('front', FRONT_FOOT), ('rear', REAR_FOOT)):
            feet[tag, which] = box(x - 0.015, x + 0.015, yf - 0.02, yf + 0.02, 0.0, 0.02)
            p[f'foot_{which}_{tag}'] = feet[tag, which]
        front = cyl(R_LEG, (x, FRONT_FOOT[0], FRONT_FOOT[1]), (x, Y_APEX, Z_APEX))
        front = front.cut(bar).cut(feet[tag, 'front'])
        rear = cyl(R_LEG, (x, Y_APEX, Z_APEX), (x, REAR_FOOT[0], REAR_FOOT[1]))
        rear = rear.cut(bar).cut(front).cut(feet[tag, 'rear'])
        p[f'leg_front_{tag}'] = front
        p[f'leg_rear_{tag}'] = rear
    zs = 0.1
    ys = FRONT_FOOT[0] + (Y_APEX - FRONT_FOOT[0]) * (zs - FRONT_FOOT[1]) / (Z_APEX - FRONT_FOOT[1])
    spreader = cyl(R_LEG, (-XS, ys, zs), (XS, ys, zs))
    spreader = spreader.cut(p['leg_front_L']).cut(p['leg_front_R'])
    p['spreader'] = spreader
    for s, tag in ((-1, 'L'), (1, 'R')):
        xa = 0.07 * s
        arm = cyl(0.008, (xa, ys, zs), (xa, 0.04, zs)).cut(spreader)
        p[f'cradle_arm_{tag}'] = arm
        pad = box(xa - 0.012, xa + 0.012, -0.045, 0.045, zs, H0).cut(arm)
        p[f'cradle_pad_{tag}'] = pad
    zy = Z_APEX
    yoke = box(-0.04, 0.04, -0.015, -0.005, zy - 0.01, zy + 0.01)
    for s in (-1, 1):
        x0, x1 = sorted((0.032 * s, 0.04 * s))
        yoke = yoke.union(box(x0, x1, -0.065, -0.015, zy - 0.01, zy + 0.01))
    p['yoke'] = yoke
    p['yoke_arm'] = cyl(0.008, (0, Y_APEX, zy), (0, -0.005, zy)).cut(bar)
    p['yoke_pad'] = box(-0.03, 0.03, -0.025, -0.015, zy - 0.015, zy + 0.015)
    return p

def _shape(w):
    if isinstance(w, cq.Workplane):
        vals = w.vals()
        return vals[0] if len(vals) == 1 else cq.Compound.makeCompound(vals)
    return w

def parts():
    out = {k: to_world(v) for k, v in guitar_local().items()}
    out.update({k: _shape(v) for k, v in stand().items()})
    return out

def connections():
    c = []
    add = lambda a, b, k: c.append({'a': a, 'b': b, 'kind': k})
    add('top', 'sides', 'glue')
    add('back', 'sides', 'glue')
    add('neck', 'sides', 'glue')
    add('neck', 'top', 'glue')
    add('neck', 'back', 'glue')
    add('fretboard', 'neck', 'glue')
    add('fretboard', 'top', 'glue')
    for n in range(1, 21):
        add(f'fret_{n:02d}', 'fretboard', 'press_fit')
    add('nut', 'neck', 'glue')
    add('nut', 'fretboard', 'glue')
    add('bridge', 'top', 'glue')
    add('saddle', 'bridge', 'press_fit')
    for k in range(1, 7):
        add(f'pin_{k}', 'bridge', 'press_fit')
        add(f'pin_{k}', 'top', 'press_fit')
    for side in 'LR':
        for i in (1, 2, 3):
            add(f'tuner_{side}{i}', 'neck', 'screw')
    names = ['E6', 'A5', 'D4', 'G3', 'B2', 'E1']
    post = ['L3', 'L2', 'L1', 'R1', 'R2', 'R3']
    for k, n in enumerate(names):
        s = f'string_{n}'
        add(s, f'pin_{k + 1}', 'rest')
        add(s, 'bridge', 'rest')
        add(s, 'saddle', 'rest')
        add(s, 'nut', 'rest')
        add(s, f'tuner_{post[k]}', 'rest')
    for g in ('sides', 'top', 'back'):
        for tag in 'LR':
            add(g, f'cradle_pad_{tag}', 'rest')
    add('neck', 'yoke_pad', 'rest')
    for tag in 'LR':
        add(f'leg_front_{tag}', 'stand_top_bar', 'weld')
        add(f'leg_rear_{tag}', 'stand_top_bar', 'weld')
        add(f'leg_rear_{tag}', f'leg_front_{tag}', 'weld')
        add(f'leg_front_{tag}', f'foot_front_{tag}', 'press_fit')
        add(f'leg_rear_{tag}', f'foot_rear_{tag}', 'press_fit')
        add('spreader', f'leg_front_{tag}', 'weld')
        add(f'cradle_arm_{tag}', 'spreader', 'weld')
        add(f'cradle_pad_{tag}', f'cradle_arm_{tag}', 'glue')
    add('yoke_arm', 'stand_top_bar', 'weld')
    add('yoke_arm', 'yoke', 'weld')
    add('yoke_pad', 'yoke', 'glue')
    return c

def materials():
    m = {}
    for k in parts():
        if k in ('top', 'sides', 'back', 'neck', 'fretboard', 'bridge'):
            m[k] = 'wood'
        elif k.startswith('fret_'):
            m[k] = 'stainless'
        elif k in ('nut', 'saddle') or k.startswith('pin_'):
            m[k] = 'plastic'
        elif k.startswith('tuner_') or k.startswith('string_'):
            m[k] = 'steel'
        elif 'pad' in k or k.startswith('foot_'):
            m[k] = 'rubber'
        else:
            m[k] = 'steel'
    return m
