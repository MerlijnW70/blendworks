import cadquery as cq
W, D = (0.6, 0.56)
T = 0.018
DADO = 0.006
BACK_T = 0.006
Z0 = 0.1
ZB = 0.11
ZTOP = 0.87
GAP = 0.002
FT = 0.018

def box(x0, x1, y0, y1, z0, z1):
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0))

def mbox(x0, x1, y0, y1, z0, z1):
    return box(W - x1, W - x0, y0, y1, z0, z1)

def cyl(r, p0, p1):
    v0, v1 = (cq.Vector(*p0), cq.Vector(*p1))
    d = v1 - v0
    return cq.Solid.makeCylinder(r, d.Length, v0, d.normalized())

def cut_all(s, cutters):
    for c in cutters:
        s = s.cut(c)
    return s

def fuse_all(shapes):
    s = shapes[0]
    for o in shapes[1:]:
        s = s.fuse(o)
    return s.clean()

def side(mirror):
    bx = mbox if mirror else box
    s = bx(0, T, 0, D, Z0, ZTOP)
    cutters = [bx(T - DADO, T, 0, D, ZB, ZB + T), bx(T - DADO, T, 0, D, ZTOP - T, ZTOP), bx(T / 2, T, D - BACK_T, D, Z0, ZTOP)]
    return cut_all(s, cutters)
HINGE_Z = (ZB + 0.1, 0.707 - 0.1)
CUP_R, CUP_X = (0.0175, 0.024)
DOOR = (0.0015, W - 0.0015, ZB, 0.707)
DRW_FRONT = (0.0015, W - 0.0015, 0.71, 0.867)
HANDLE_Z = {'door': 0.66, 'drawer': 0.79}
POST_DX = 0.064
HOLE_R, SHANK_R, HEAD_R = (0.0022, 0.002, 0.004)
SL_T = 0.0127
DB_X0, DB_X1 = (T + SL_T, W - T - SL_T)
DB_Y0, DB_Y1 = (-GAP, 0.498)
DB_Z0, DB_Z1 = (0.73, 0.84)
DT = 0.012
SL_Z0 = 0.745

def handle(zc):
    xc = W / 2
    yf = -GAP - FT
    posts = [cyl(0.005, (xc + s * POST_DX, yf, zc), (xc + s * POST_DX, yf - 0.03, zc)) for s in (-1, 1)]
    bar = cyl(0.006, (xc - POST_DX - 0.016, yf - 0.032, zc), (xc + POST_DX + 0.016, yf - 0.032, zc))
    return fuse_all(posts + [bar])

def handle_holes(zc, y0, y1):
    return [cyl(HOLE_R, (W / 2 + s * POST_DX, y0, zc), (W / 2 + s * POST_DX, y1, zc)) for s in (-1, 1)]

def handle_screw(s, zc, y_back):
    x = W / 2 + s * POST_DX
    head = cyl(HEAD_R, (x, y_back, zc), (x, y_back + 0.003, zc))
    shank = cyl(SHANK_R, (x, y_back, zc), (x, -GAP - FT - 0.012, zc))
    return head.fuse(shank).clean()

def parts():
    p = {}
    p['side_left'] = side(False)
    p['side_right'] = side(True)
    p['bottom'] = box(T - DADO, W - T + DADO, 0, D - BACK_T, ZB, ZB + T)
    p['top'] = box(T - DADO, W - T + DADO, 0, D - BACK_T, ZTOP - T, ZTOP)
    p['back'] = box(T / 2, W - T / 2, D - BACK_T, D, ZB, ZTOP)
    p['countertop'] = box(0, W, -0.04, D + 0.04, ZTOP, ZTOP + 0.03)
    for i, (x, y) in enumerate([(0.06, 0.06), (W - 0.06, 0.06), (0.06, 0.48), (W - 0.06, 0.48)]):
        pad = cyl(0.025, (x, y, 0), (x, y, 0.01))
        spindle = cyl(0.008, (x, y, 0.01), (x, y, 0.1))
        p[f'foot_spindle_{i}'] = pad.fuse(spindle).clean()
        p[f'foot_socket_{i}'] = cyl(0.03, (x, y, 0.08), (x, y, ZB))
    x0, x1, z0, z1 = DOOR
    door = box(x0, x1, -GAP - FT, -GAP, z0, z1)
    bores = [cyl(CUP_R, (CUP_X, -GAP - 0.012, hz), (CUP_X, -GAP, hz)) for hz in HINGE_Z]
    p['door'] = cut_all(door, bores + handle_holes(HANDLE_Z['door'], -GAP - FT, -GAP))
    for i, hz in enumerate(HINGE_Z):
        cup = cyl(CUP_R, (CUP_X, -GAP - 0.012, hz), (CUP_X, -GAP, hz))
        knuckle = box(0.022, 0.034, -GAP, 0, hz - 0.006, hz + 0.006)
        p[f'hinge_cup_{i}'] = cup.fuse(knuckle).clean()
        p[f'hinge_arm_{i}'] = box(0.02, 0.036, 0, 0.06, hz - 0.012, hz + 0.012)
        p[f'hinge_plate_{i}'] = box(T, 0.02, 0.03, 0.07, hz - 0.02, hz + 0.02)
    x0, x1, z0, z1 = DRW_FRONT
    p['drawer_front'] = cut_all(box(x0, x1, -GAP - FT, -GAP, z0, z1), handle_holes(HANDLE_Z['drawer'], -GAP - FT, -GAP))
    p['drawer_side_left'] = cut_all(box(DB_X0, DB_X0 + DT, DB_Y0, DB_Y1, DB_Z0, DB_Z1), [box(DB_X0 + DT / 2, DB_X0 + DT, DB_Y0, DB_Y1, DB_Z0, DB_Z0 + 0.006)])
    p['drawer_side_right'] = cut_all(box(DB_X1 - DT, DB_X1, DB_Y0, DB_Y1, DB_Z0, DB_Z1), [box(DB_X1 - DT, DB_X1 - DT / 2, DB_Y0, DB_Y1, DB_Z0, DB_Z0 + 0.006)])
    p['drawer_bottom'] = box(DB_X0 + DT / 2, DB_X1 - DT / 2, DB_Y0, DB_Y1, DB_Z0, DB_Z0 + 0.006)
    p['drawer_box_front'] = cut_all(box(DB_X0 + DT, DB_X1 - DT, DB_Y0, DB_Y0 + DT, DB_Z0 + 0.006, DB_Z1), handle_holes(HANDLE_Z['drawer'], DB_Y0, DB_Y0 + DT))
    p['drawer_box_back'] = box(DB_X0 + DT, DB_X1 - DT, DB_Y1 - DT, DB_Y1, DB_Z0 + 0.006, DB_Z1)
    for name, bx in (('left', box), ('right', mbox)):
        web = bx(T, T + 0.001, 0.005, 0.505, SL_Z0, SL_Z0 + 0.045)
        fl_b = bx(T + 0.001, 0.03, 0.005, 0.505, SL_Z0, SL_Z0 + 0.001)
        fl_t = bx(T + 0.001, 0.03, 0.005, 0.505, SL_Z0 + 0.044, SL_Z0 + 0.045)
        p[f'slide_outer_{name}'] = fuse_all([web, fl_b, fl_t])
        p[f'slide_inner_{name}'] = bx(0.021, DB_X0, 0.01, 0.46, SL_Z0 + 0.001, SL_Z0 + 0.036)
    p['handle_door'] = handle(HANDLE_Z['door'])
    p['handle_drawer'] = handle(HANDLE_Z['drawer'])
    for j, s in enumerate((-1, 1)):
        p[f'screw_door_{j}'] = handle_screw(s, HANDLE_Z['door'], -GAP)
        p[f'screw_drawer_{j}'] = handle_screw(s, HANDLE_Z['drawer'], DB_Y0 + DT)
    return p

def connections():
    c = []

    def add(a, b, k):
        c.append({'a': a, 'b': b, 'kind': k})
    for s in ('side_left', 'side_right'):
        add(s, 'bottom', 'dado')
        add(s, 'top', 'dado')
        add(s, 'back', 'glue')
        add(s, 'countertop', 'rest')
    add('back', 'bottom', 'glue')
    add('back', 'top', 'glue')
    add('top', 'countertop', 'rest')
    add('back', 'countertop', 'rest')
    for i in range(4):
        add(f'foot_spindle_{i}', f'foot_socket_{i}', 'thread')
        add(f'foot_socket_{i}', 'bottom', 'screw')
    for i in range(2):
        add(f'hinge_cup_{i}', 'door', 'screw')
        add(f'hinge_cup_{i}', f'hinge_arm_{i}', 'hinge')
        add(f'hinge_arm_{i}', f'hinge_plate_{i}', 'snap')
        add(f'hinge_plate_{i}', 'side_left', 'screw')
    for name in ('left', 'right'):
        add(f'slide_outer_{name}', f'side_{name}', 'screw')
        add(f'slide_inner_{name}', f'slide_outer_{name}', 'slide')
        add(f'slide_inner_{name}', f'drawer_side_{name}', 'screw')
        add(f'drawer_side_{name}', 'drawer_bottom', 'dado')
        add(f'drawer_side_{name}', 'drawer_box_front', 'glue')
        add(f'drawer_side_{name}', 'drawer_box_back', 'glue')
        add(f'drawer_side_{name}', 'drawer_front', 'screw')
    add('drawer_bottom', 'drawer_box_front', 'glue')
    add('drawer_bottom', 'drawer_box_back', 'glue')
    add('drawer_bottom', 'drawer_front', 'glue')
    add('drawer_box_front', 'drawer_front', 'screw')
    for j in range(2):
        add(f'screw_door_{j}', 'door', 'screw')
        add(f'screw_door_{j}', 'handle_door', 'thread')
        add(f'screw_drawer_{j}', 'drawer_box_front', 'screw')
        add(f'screw_drawer_{j}', 'handle_drawer', 'thread')
    add('handle_door', 'door', 'rest')
    add('handle_drawer', 'drawer_front', 'rest')
    return c

def materials():
    m = {}
    for name in parts():
        if name.startswith(('hinge', 'screw', 'slide', 'foot_spindle')):
            m[name] = 'steel'
        elif name.startswith(('foot_socket',)):
            m[name] = 'plastic'
        elif name.startswith('handle'):
            m[name] = 'stainless'
        elif name == 'countertop':
            m[name] = 'stone'
        elif name in ('back', 'drawer_bottom'):
            m[name] = 'mdf'
        else:
            m[name] = 'plywood'
    return m
