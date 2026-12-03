import math

import numpy

ARC_POINTS = 24
WHEEL_SOURCES = {
    "wheel": "process: a cutting wheel of stone or diamond-set copper turns against the glass while the cutter moves the piece along a straight line; the cut is the wheel's edge profile swept along that line, and its ends run out on the wheel's radius",
    "mitre": "process: a mitre wheel has a V edge, commonly 60 to 120 degrees included, that cuts V grooves; crossing grooves leave raised diamonds, radial grooves from one point a star",
    "flat": "process: a flat-edged wheel cuts flat facets (flats, panels) as wide as its edge",
}


def stadium(length, radius, points=ARC_POINTS):
    right = [(length + radius * math.cos(angle), radius + radius * math.sin(angle)) for angle in numpy.linspace(-math.pi / 2.0, math.pi / 2.0, points)]
    left = [(radius * math.cos(angle), radius + radius * math.sin(angle)) for angle in numpy.linspace(math.pi / 2.0, 3.0 * math.pi / 2.0, points)]
    return numpy.array(right + left)


def wheel_rings(length, radius, profile, angle, width):
    if profile == "flat":
        return [(-width / 2.0, radius), (width / 2.0, radius)]
    inset = (width / 2.0) / math.tan(math.radians(angle) / 2.0)
    if inset >= radius:
        raise ValueError(f"a {angle} degree wheel {width} m thick is deeper than its radius; use a larger wheel")
    return [(-width / 2.0, radius - inset), (0.0, radius), (width / 2.0, radius - inset)]


def swept_wheel(start, end, normal, depth, radius, profile="mitre", angle=90.0, width=0.004):
    start, end, normal = (numpy.asarray(value, dtype=float) for value in (start, end, normal))
    along = end - start
    length = float(numpy.linalg.norm(along))
    if length < 1e-9:
        raise ValueError("a cut needs two different points")
    along /= length
    normal = normal - along * float(normal @ along)
    normal /= max(float(numpy.linalg.norm(normal)), 1e-12)
    axis = numpy.cross(along, normal)
    origin = start - normal * depth
    rings = wheel_rings(length, radius, profile, angle, width)
    verts, faces = [], []
    count = None
    for offset, ring_radius in rings:
        shape = stadium(length, ring_radius)
        shape[:, 1] += radius - ring_radius
        count = len(shape)
        verts.extend(origin + along * x + normal * y + axis * offset for x, y in shape)
    for ring in range(len(rings) - 1):
        a, b = ring * count, (ring + 1) * count
        for k in range(count):
            k1 = (k + 1) % count
            faces.append((a + k, a + k1, b + k1, b + k))
    centre_first = len(verts)
    verts.append(origin + along * length / 2.0 + normal * radius + axis * rings[0][0])
    centre_last = len(verts)
    verts.append(origin + along * length / 2.0 + normal * radius + axis * rings[-1][0])
    last = (len(rings) - 1) * count
    for k in range(count):
        k1 = (k + 1) % count
        faces.append((centre_first, k1, k))
        faces.append((centre_last, last + k, last + k1))
    return numpy.array(verts), faces
