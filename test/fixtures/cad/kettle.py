import cadquery as cq
from cadquery import Vector as V

def cyl(r, h, pnt, d):
    return cq.Workplane().add(cq.Solid.makeCylinder(r, h, V(*pnt), V(*d)))

def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane().add(cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0)))

def xz_prism(pts, half):
    return cq.Workplane('XZ').polyline(pts).close().extrude(half, both=True)

def revolve(pts):
    return cq.Workplane('XZ').polyline(pts).close().revolve(360, (0, 0, 0), (0, 1, 0))
_CACHE = {}

def _build():
    if _CACHE:
        return _CACHE
    envelope = revolve([(0, 0.045), (0.072, 0.045), (0.067, 0.195), (0.067, 0.215), (0, 0.215)])
    envelope = envelope.faces('<Z').edges().fillet(0.006)
    inner = revolve([(0, 0.0458), (0.0712, 0.0458), (0.0662, 0.195), (0.0662, 0.216), (0, 0.216)])
    inner = inner.faces('<Z').edges().fillet(0.0052)
    shell = envelope.cut(inner)
    screw_z = 0.069
    shell = shell.cut(cyl(0.0017, 0.03, (-0.085, 0, screw_z), (1, 0, 0)))
    cavity = envelope.cut(shell)
    plate = cyl(0.058, 0.008, (0, 0, 0.037), (0, 0, 1))
    element = cyl(0.045, 0.004, (0, 0, 0.033), (0, 0, 1)).cut(cyl(0.035, 0.004, (0, 0, 0.033), (0, 0, 1)))
    cover = cyl(0.073, 0.032, (0, 0, 0.02), (0, 0, 1)).cut(envelope).cut(cyl(0.0605, 0.022, (0, 0, 0.024), (0, 0, 1))).cut(cyl(0.0135, 0.012, (0, 0, 0.019), (0, 0, 1)))
    ring = revolve([(0.067, 0.203), (0.0705, 0.203), (0.0705, 0.225), (0.06, 0.225), (0.06, 0.221), (0.055, 0.221), (0.055, 0.215), (0.067, 0.215)])
    beak = xz_prism([(0.06, 0.198), (0.088, 0.214), (0.103, 0.235), (0.098, 0.239), (0.06, 0.229)], 0.017)
    channel = xz_prism([(0.05, 0.2015), (0.087, 0.2175), (0.1, 0.2365), (0.096, 0.245), (0.05, 0.245)], 0.013)
    collar = ring.union(beak).cut(channel).cut(envelope)
    filt = box(0.075, 0.0756, -0.013, 0.013, 0.2135, 0.232)
    pts = []
    y = -0.0105
    while y <= 0.0106:
        z = 0.216
        while z <= 0.2296:
            pts.append((y, z))
            z += 0.0024
        y += 0.0024
    holes = cq.Workplane('YZ', origin=(0.074, 0, 0)).pushPoints(pts).circle(0.0007).extrude(0.003)
    filt = filt.cut(holes)
    pin_x, pin_z = (-0.064, 0.2295)
    lid = cyl(0.0595, 0.005, (0, 0, 0.221), (0, 0, 1)).union(cyl(0.05, 0.003, (0, 0, 0.226), (0, 0, 1))).union(box(-0.064, -0.055, -0.008, 0.008, 0.226, 0.231)).union(cyl(0.0035, 0.016, (pin_x, -0.008, pin_z), (0, 1, 0))).cut(cyl(0.0018, 0.02, (pin_x, -0.01, pin_z), (0, 1, 0)))
    pin = cyl(0.0015, 0.026, (pin_x, -0.013, pin_z), (0, 1, 0))
    handle = xz_prism([(-0.0605, 0.225), (-0.0605, 0.24), (-0.1, 0.24), (-0.124, 0.222), (-0.128, 0.09), (-0.112, 0.058), (-0.06, 0.058)], 0.013)
    try:
        handle = handle.edges('|Y').fillet(0.003)
    except Exception:
        pass
    handle = handle.cut(xz_prism([(-0.06, 0.08), (-0.1, 0.08), (-0.106, 0.09), (-0.106, 0.188), (-0.098, 0.198), (-0.06, 0.198)], 0.02)).cut(box(-0.076, -0.059, -0.0085, 0.0085, 0.225, 0.25)).cut(cyl(0.00145, 0.03, (pin_x, -0.015, pin_z), (0, 1, 0))).cut(box(-0.098, -0.082, -0.0065, 0.0065, 0.057, 0.066)).cut(box(-0.098, -0.082, -0.007, 0.007, 0.232, 0.241)).cut(cyl(0.0012, 0.025, (-0.092, 0, screw_z), (1, 0, 0))).cut(envelope).cut(collar)
    switch = box(-0.0975, -0.0825, -0.006, 0.006, 0.0555, 0.0655).union(cyl(0.001, 0.013, (-0.09, -0.0065, 0.062), (0, 1, 0)))
    button = box(-0.0975, -0.0825, -0.0065, 0.0065, 0.232, 0.2445)
    head = cyl(0.0035, 0.008, (-0.0735, 0, screw_z), (1, 0, 0)).intersect(cavity)
    shank = cyl(0.0015, 0.02, (-0.086, 0, screw_z), (1, 0, 0))
    screw = head.union(shank)
    base = cyl(0.08, 0.02, (0, 0, 0), (0, 0, 1)).faces('>Z').edges().fillet(0.004)
    base = base.cut(cyl(0.0028, 0.04, (0, 0.045, 0.008), (0, 1, 0)))
    connector = cyl(0.012, 0.01, (0, 0, 0.02), (0, 0, 1))
    cr = 0.003
    path_pts = [(0, 0.047, 0.008), (0, 0.09, 0.008), (0, 0.11, cr), (0.04, 0.18, cr), (0.12, 0.22, cr), (0.22, 0.23, cr)]
    path = cq.Wire.makePolygon([V(*p) for p in path_pts])
    prof = cq.Workplane(cq.Plane(origin=path_pts[0], xDir=(1, 0, 0), normal=(0, 1, 0))).circle(cr)
    cable = prof.sweep(cq.Workplane().add(path), transition='round')
    _CACHE.update({'body_shell': shell, 'heating_plate': plate, 'heating_element': element, 'bottom_cover': cover, 'top_collar': collar, 'spout_filter': filt, 'lid': lid, 'hinge_pin': pin, 'handle': handle, 'switch': switch, 'latch_button': button, 'handle_screw': screw, 'power_base': base, 'base_connector': connector, 'cable': cable})
    return _CACHE

def parts():
    return dict(_build())

def connections():
    c = [('power_base', 'base_connector', 'screw'), ('power_base', 'cable', 'press_fit'), ('power_base', 'bottom_cover', 'rest'), ('bottom_cover', 'body_shell', 'snap'), ('heating_plate', 'body_shell', 'weld'), ('heating_element', 'heating_plate', 'weld'), ('top_collar', 'body_shell', 'snap'), ('spout_filter', 'top_collar', 'slide'), ('lid', 'top_collar', 'rest'), ('lid', 'hinge_pin', 'hinge'), ('hinge_pin', 'handle', 'press_fit'), ('handle', 'top_collar', 'snap'), ('handle', 'body_shell', 'screw'), ('handle_screw', 'body_shell', 'screw'), ('handle_screw', 'handle', 'thread'), ('switch', 'handle', 'pivot'), ('latch_button', 'handle', 'slide')]
    return [{'a': a, 'b': b, 'kind': k} for a, b, k in c]

def materials():
    m = {name: 'plastic' for name in parts()}
    m.update({'body_shell': 'stainless', 'heating_plate': 'stainless', 'heating_element': 'copper', 'hinge_pin': 'steel', 'handle_screw': 'steel', 'spout_filter': 'stainless', 'cable': 'rubber'})
    return m

def colors():
    return {'handle': [0.02, 0.02, 0.02], 'lid': [0.02, 0.02, 0.02], 'power_base': [0.02, 0.02, 0.02], 'switch': [0.5, 0.04, 0.03]}
