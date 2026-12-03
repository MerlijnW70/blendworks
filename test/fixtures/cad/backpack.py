import math
import cadquery as cq
W, D0, D1, H = (0.15, -0.1, 0.08, 0.46)
T = 0.003

def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane('XY').box(x1 - x0, y1 - y0, z1 - z0).translate(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))

def strap_y(z):
    if z >= 0.39 or z <= 0.1:
        return 0.1
    return 0.1 + 0.06 * math.sin(math.pi * (0.39 - z) / 0.29)

def strap_band(z0, z1, off0, off1, xc, width, n=24):
    zs = [z1 - (z1 - z0) * i / n for i in range(n + 1)]
    zs = sorted(set((round(z, 6) for z in zs + [z for z in (0.39, 0.1) if z0 < z < z1])), reverse=True)
    outer = [(strap_y(z) + off1, z) for z in zs]
    inner = [(strap_y(z) + off0, z) for z in reversed(zs)]
    pts = outer + inner
    wp = cq.Workplane('YZ', origin=(xc - width / 2, 0, 0)).polyline(pts).close().extrude(width)
    return wp

def handle():

    def hz(x):
        if abs(x) >= 0.04:
            return H + T
        return H + T + 0.035 * math.cos(math.pi * x / 0.08)
    n = 30
    xs = sorted(set((round(x, 6) for x in [-0.06 + 0.12 * i / n for i in range(n + 1)] + [-0.04, 0.04])))
    top = [(x, hz(x) + 0.005) for x in xs]
    bot = [(x, hz(x)) for x in reversed(xs)]
    return cq.Workplane('XZ', origin=(0, 0.055, 0)).polyline(top + bot).close().extrude(0.025)

def parts():
    p = {}
    p['bottom_panel'] = box(-W, W, D0, D1, 0, T)
    p['front_panel'] = box(-W, W, D0, D0 + T, T, H)
    p['back_panel'] = box(-W, W, D1 - T, D1, T, H)
    p['left_panel'] = box(-W, -W + T, D0 + T, D1 - T, T, H)
    p['right_panel'] = box(W - T, W, D0 + T, D1 - T, T, H)
    p['top_panel'] = box(-W, W, D0, D1, H, H + T)
    p['jacket_roll'] = cq.Workplane('YZ').circle(0.06).extrude(0.26).translate((-0.13, -0.025, T + 0.06)).edges().fillet(0.02)
    p['book'] = box(-0.11, 0.11, 0.045, 0.075, T, 0.3).edges('|Y').fillet(0.01)
    p['back_foam'] = box(-0.13, 0.13, D1, 0.1, 0.04, 0.42).edges('|Y').fillet(0.02)
    for side, xc in (('left', -0.07), ('right', 0.07)):
        p[f'{side}_strap_pad'] = strap_band(0.17, 0.42, 0.0, 0.015, xc, 0.055)
        p[f'{side}_buckle'] = strap_band(0.15, 0.17, -0.002, 0.018, xc, 0.065, n=4)
        p[f'{side}_strap_webbing'] = strap_band(0.07, 0.15, 0.0, 0.003, xc, 0.035)
    p['grab_handle'] = handle()
    p['front_pocket'] = box(-0.11, 0.11, -0.14, D0, 0.05, 0.28).faces('<Y').edges().fillet(0.015)
    p['pocket_zipper'] = box(-0.1, 0.1, -0.143, -0.14, 0.247, 0.253)
    p['zip_pull'] = box(0.06, 0.07, -0.146, -0.143, 0.225, 0.25)
    return p

def connections():
    c = []
    walls = ['front_panel', 'back_panel', 'left_panel', 'right_panel']
    for w in walls:
        c.append({'a': w, 'b': 'bottom_panel', 'kind': 'stitch'})
        c.append({'a': w, 'b': 'top_panel', 'kind': 'stitch'})
    for s in ('left_panel', 'right_panel'):
        c.append({'a': s, 'b': 'front_panel', 'kind': 'stitch'})
        c.append({'a': s, 'b': 'back_panel', 'kind': 'stitch'})
    c.append({'a': 'jacket_roll', 'b': 'bottom_panel', 'kind': 'rest'})
    c.append({'a': 'book', 'b': 'bottom_panel', 'kind': 'rest'})
    c.append({'a': 'back_foam', 'b': 'back_panel', 'kind': 'stitch'})
    for side in ('left', 'right'):
        c.append({'a': f'{side}_strap_pad', 'b': 'back_foam', 'kind': 'stitch'})
        c.append({'a': f'{side}_buckle', 'b': f'{side}_strap_pad', 'kind': 'stitch'})
        c.append({'a': f'{side}_strap_webbing', 'b': f'{side}_buckle', 'kind': 'slide'})
        c.append({'a': f'{side}_strap_webbing', 'b': 'back_foam', 'kind': 'stitch'})
    c.append({'a': 'grab_handle', 'b': 'top_panel', 'kind': 'stitch'})
    c.append({'a': 'front_pocket', 'b': 'front_panel', 'kind': 'stitch'})
    c.append({'a': 'pocket_zipper', 'b': 'front_pocket', 'kind': 'stitch'})
    c.append({'a': 'zip_pull', 'b': 'pocket_zipper', 'kind': 'slide'})
    return c

def materials():
    m = {k: 'fabric' for k in parts()}
    m['back_foam'] = 'foam'
    m['left_strap_pad'] = m['right_strap_pad'] = 'foam'
    m['left_buckle'] = m['right_buckle'] = 'plastic'
    m['pocket_zipper'] = 'plastic'
    m['zip_pull'] = 'steel'
    m['book'] = 'paper'
    return m
