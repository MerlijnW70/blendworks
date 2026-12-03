import math
import cadquery as cq
T = 0.018
W = 0.15
YF0, YF1 = (-0.083, -0.065)
YB0, YB1 = (0.065, 0.083)
EAVE = 0.22
PITCH = 45.0
RIDGE = EAVE + W / 2 * math.tan(math.radians(PITCH))
HOLE_D, HOLE_Z = (0.032, 0.16)
SPIKE_H = 0.6
PLATE = 0.004
SOCK_H = 0.15
POST = 0.07
SOCK_WALL = 0.003
POST_TOP = 1.6
Z0 = POST_TOP

def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane('XY').box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))

def nail(p, d, length, shank_r=0.00125, head_r=0.003, head_t=0.001):
    v = cq.Vector(*d).normalized()
    p = cq.Vector(*p)
    shank = cq.Solid.makeCylinder(shank_r, length, p, v)
    head = cq.Solid.makeCylinder(head_r, head_t, p - v * head_t, v)
    return cq.Workplane('XY').add(shank.fuse(head).clean())

def gable(y0, y1, hole=False):
    pts = [(-W / 2, 0), (W / 2, 0), (W / 2, EAVE), (0, RIDGE), (-W / 2, EAVE)]
    wp = cq.Workplane('XZ', origin=(0, y1, 0)).polyline(pts).close().extrude(y1 - y0)
    if hole:
        cutter = cq.Workplane('XZ', origin=(0, y1 + 0.01, 0)).center(0, HOLE_Z).circle(HOLE_D / 2).extrude(0.05)
        wp = wp.cut(cutter)
    return wp

def roof_board(side):
    c = math.cos(math.radians(PITCH))
    s = math.sin(math.radians(PITCH))
    R = (0.0, RIDGE)
    d = (side * c, -s)
    n = (side * s, c)
    L = W / 2 / c + 0.03
    start = -T if side > 0 else 0.0
    A = (R[0] + start * d[0], R[1] + start * d[1])
    B = (R[0] + L * d[0], R[1] + L * d[1])
    C = (B[0] + T * n[0], B[1] + T * n[1])
    D = (A[0] + T * n[0], A[1] + T * n[1])
    y0, y1 = (-0.123, 0.093)
    return cq.Workplane('XZ', origin=(0, y1, 0)).polyline([A, B, C, D]).close().extrude(y1 - y0)

def roof_nail_points(side, u):
    c = math.cos(math.radians(PITCH))
    s = math.sin(math.radians(PITCH))
    d = (side * c, -s)
    n = (side * s, c)
    x = u * d[0] + T * n[0]
    z = RIDGE + u * d[1] + T * n[1]
    return ((x, z), (-n[0], 0.0, -n[1]))

def _box_parts():
    p = {}
    p['front'] = gable(YF0, YF1, hole=True)
    p['back'] = gable(YB0, YB1)
    p['side_right'] = box(W / 2 - T, W / 2, YF1, YB0, 0, EAVE)
    p['side_hinged'] = box(-W / 2, -W / 2 + T, YF1, YB0, 0.002, EAVE - 0.002)
    p['floor'] = box(-W / 2 + T, W / 2 - T, YF1, YB0, 0, T)
    p['roof_left'] = roof_board(-1)
    p['roof_right'] = roof_board(+1)
    p['turn_button'] = box(-W / 2 - 0.01, -W / 2, 0.045, 0.085, 0.03, 0.045)
    p['button_screw'] = nail((-W / 2 - 0.01, 0.074, 0.0375), (1, 0, 0), 0.035, shank_r=0.0015, head_r=0.0035, head_t=0.0015)
    xs = W / 2 - T / 2
    for tag, y, dy in (('f', YF0, 1), ('b', YB1, -1)):
        for i, z in enumerate((0.05, 0.17)):
            p[f'nail_{tag}_side{i}'] = nail((xs, y, z), (0, dy, 0), 0.045)
        p[f'pivot_{tag}'] = nail((-xs, y, EAVE - 0.015), (0, dy, 0), 0.04)
        for i, x in enumerate((-0.03, 0.03)):
            p[f'nail_{tag}_floor{i}'] = nail((x, y, T / 2), (0, dy, 0), 0.045)
    for i, y in enumerate((-0.04, 0.04)):
        p[f'nail_side_floor{i}'] = nail((W / 2, y, T / 2), (-1, 0, 0), 0.045)
    for side, tag in ((-1, 'l'), (1, 'r')):
        (x, z), dvec = roof_nail_points(side, 0.06)
        for g, y in (('f', (YF0 + YF1) / 2), ('b', (YB0 + YB1) / 2)):
            p[f'nail_roof_{tag}{g}'] = nail((x, y, z), dvec, 0.04)
    for i, x in enumerate((-0.02, 0.02)):
        p[f'nail_post{i}'] = nail((x, 0.0, T), (0, 0, -1), 0.05)
    return p

def parts():
    out = {}
    fin_xz = cq.Workplane('XZ').polyline([(-0.02, 0), (0.02, 0), (POST / 2 + SOCK_WALL, SPIKE_H), (-(POST / 2 + SOCK_WALL), SPIKE_H)]).close().extrude(0.002, both=True)
    fin_yz = fin_xz.rotate((0, 0, 0), (0, 0, 1), 90)
    out['spike'] = fin_xz.union(fin_yz)
    o = POST / 2 + SOCK_WALL
    plate = box(-o, o, -o, o, SPIKE_H, SPIKE_H + PLATE)
    tube = box(-o, o, -o, o, SPIKE_H + PLATE, SPIKE_H + PLATE + SOCK_H).cut(box(-POST / 2, POST / 2, -POST / 2, POST / 2, SPIKE_H + PLATE, SPIKE_H + PLATE + SOCK_H))
    out['socket'] = plate.union(tube)
    out['post'] = box(-POST / 2, POST / 2, -POST / 2, POST / 2, SPIKE_H + PLATE, POST_TOP)
    for k, v in _box_parts().items():
        out[k] = v.translate((0, 0, Z0))
    fasteners = [k for k in out if k.startswith(('nail', 'pivot')) or k == 'button_screw']
    for f in fasteners:
        for k in list(out):
            if k in fasteners:
                continue
            if out[k].intersect(out[f]).val().Volume() > 1e-12:
                out[k] = out[k].cut(out[f])
    return out

def connections():
    c = [{'a': 'spike', 'b': 'socket', 'kind': 'weld'}, {'a': 'post', 'b': 'socket', 'kind': 'press_fit'}, {'a': 'floor', 'b': 'post', 'kind': 'rest'}, {'a': 'front', 'b': 'side_right', 'kind': 'nail'}, {'a': 'back', 'b': 'side_right', 'kind': 'nail'}, {'a': 'front', 'b': 'floor', 'kind': 'nail'}, {'a': 'back', 'b': 'floor', 'kind': 'nail'}, {'a': 'side_right', 'b': 'floor', 'kind': 'nail'}, {'a': 'roof_left', 'b': 'front', 'kind': 'nail'}, {'a': 'roof_left', 'b': 'back', 'kind': 'nail'}, {'a': 'roof_right', 'b': 'front', 'kind': 'nail'}, {'a': 'roof_right', 'b': 'back', 'kind': 'nail'}, {'a': 'roof_left', 'b': 'roof_right', 'kind': 'rest'}, {'a': 'side_hinged', 'b': 'front', 'kind': 'hinge'}, {'a': 'side_hinged', 'b': 'back', 'kind': 'hinge'}, {'a': 'turn_button', 'b': 'back', 'kind': 'pivot'}, {'a': 'turn_button', 'b': 'side_hinged', 'kind': 'rest'}, {'a': 'button_screw', 'b': 'turn_button', 'kind': 'screw'}, {'a': 'button_screw', 'b': 'back', 'kind': 'screw'}]
    nail_targets = {'nail_f_side0': ('front', 'side_right'), 'nail_f_side1': ('front', 'side_right'), 'nail_b_side0': ('back', 'side_right'), 'nail_b_side1': ('back', 'side_right'), 'pivot_f': ('front', 'side_hinged'), 'pivot_b': ('back', 'side_hinged'), 'nail_f_floor0': ('front', 'floor'), 'nail_f_floor1': ('front', 'floor'), 'nail_b_floor0': ('back', 'floor'), 'nail_b_floor1': ('back', 'floor'), 'nail_side_floor0': ('side_right', 'floor'), 'nail_side_floor1': ('side_right', 'floor'), 'nail_roof_lf': ('roof_left', 'front'), 'nail_roof_lb': ('roof_left', 'back'), 'nail_roof_rf': ('roof_right', 'front'), 'nail_roof_rb': ('roof_right', 'back'), 'nail_post0': ('floor', 'post'), 'nail_post1': ('floor', 'post')}
    for n, (a, b) in nail_targets.items():
        kind = 'pivot' if n.startswith('pivot') else 'nail'
        c.append({'a': n, 'b': a, 'kind': 'nail'})
        c.append({'a': n, 'b': b, 'kind': kind})
    c.append({'a': 'floor', 'b': 'post', 'kind': 'nail'})
    return c

def materials():
    m = {}
    for k in list(_box_parts()) + ['spike', 'socket', 'post']:
        if k.startswith(('nail', 'pivot')) or k == 'button_screw':
            m[k] = 'steel'
        elif k in ('spike', 'socket'):
            m[k] = 'steel'
        else:
            m[k] = 'wood'
    return m
