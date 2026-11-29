"""Joint sets of rock: blocks bounded by joints whose spacing and orientation scatter as measured; docs/research/rock-realism.md.

- Granite breaks along three joint sets, two steep sets and a set of sheeting joints near parallel to the ground (Jahns
  1943; Twidale 1982), so a loose block is a hexahedron bounded by two joints of each set. The steep sets meet at about 60
  to 90 degrees, rarely square (Pollard and Aydin 1988): here 90 degrees less up to CROSSING, and sheeting follows the
  ground's slope, here tilted by up to SHEETING_TILT.
- The planes of one set are not parallel: their poles scatter about the set's mean pole as a Fisher distribution (Fisher
  1953); joint sets measured in the field have concentrations of about 10 to 100 (Priest 1993), DISPERSION here, a mean
  deviation of about 11 degrees.
- Spacings along a set are close to negative exponential (Priest and Hudson 1976), so neighbouring blocks of one rock differ
  widely in size; the ISRM (1978) classes name 0.2 to 0.6 m moderate and 0.6 to 2 m wide, the spacing of granite that sheds
  boulders, SPACING here.
"""
import numpy

from .polyhedron import Solid, box_uv, split

DISPERSION = 40.0
SPACING = (1.2, 0.9, 0.6)
CROSSING = 30.0
SHEETING_TILT = 15.0
LEAST_SPACING_SHARE = 0.15
MAX_CELLS = 2000


def fisher_pole(rng, mean, concentration):
    """A unit pole drawn from the Fisher distribution of the given concentration about the mean pole: the angle from the mean
    has cos t = 1 + ln(1 - u (1 - exp(-2 k))) / k, the azimuth is uniform."""
    mean = numpy.asarray(mean, dtype=numpy.float64)
    mean = mean / numpy.linalg.norm(mean)
    cosine = 1.0 + numpy.log(1.0 - rng.uniform() * (1.0 - numpy.exp(-2.0 * concentration))) / concentration
    sine = numpy.sqrt(max(0.0, 1.0 - cosine * cosine))
    azimuth = rng.uniform(0.0, 2.0 * numpy.pi)
    helper = numpy.array([1.0, 0.0, 0.0]) if abs(mean[0]) < 0.9 else numpy.array([0.0, 1.0, 0.0])
    first = numpy.cross(mean, helper)
    first /= numpy.linalg.norm(first)
    second = numpy.cross(mean, first)
    return cosine * mean + sine * (numpy.cos(azimuth) * first + numpy.sin(azimuth) * second)


def family_poles(rng):
    """Mean poles of the three sets: a steep set at a random strike, the second steep set crossing it at 90 degrees less
    up to CROSSING either way, and sheeting tilted from vertical by up to SHEETING_TILT."""
    strike = rng.uniform(0.0, 2.0 * numpy.pi)
    second = strike + numpy.radians(90.0 + rng.uniform(-CROSSING, CROSSING))
    tilt, towards = numpy.radians(rng.uniform(0.0, SHEETING_TILT)), rng.uniform(0.0, 2.0 * numpy.pi)
    return numpy.array([[numpy.cos(strike), numpy.sin(strike), 0.0], [numpy.cos(second), numpy.sin(second), 0.0],
                        [numpy.sin(tilt) * numpy.cos(towards), numpy.sin(tilt) * numpy.sin(towards), numpy.cos(tilt)]])


def box(half):
    """An axis-aligned box of the given half extents as a Solid with box UVs."""
    corners = numpy.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], dtype=numpy.float64) * numpy.asarray(half)
    faces = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    solid = Solid(corners, faces, [[(0.0, 0.0)] * 4 for _ in faces], [0] * len(faces))
    solid.uvs = [[box_uv(corners[index], solid.face_normal(face)) for index in face] for face in faces]
    return solid


def cut(solid, normal, offset, slot):
    """The part of a solid with normal . x <= offset, the solid itself when the plane misses it, None when nothing is left."""
    distance = solid.used_points() @ normal - offset
    if distance.max() <= 0.0:
        return solid
    if distance.min() >= 0.0:
        return None
    return split(solid, normal, offset, slot, sides=(1,)).get(1)


def joint_block(rng, spans, concentration=DISPERSION, slot=0):
    """A block between two joints of each of three sets (family_poles), its spans between the joints of a set along the
    set's pole: every face plane is drawn on its own from the Fisher distribution, so opposite faces are not parallel."""
    spans = numpy.asarray(spans, dtype=numpy.float64)
    block = box(numpy.full(3, 2.0 * spans.max()))
    for family, span in zip(family_poles(rng), spans):
        for sign in (1.0, -1.0):
            pole = fisher_pole(rng, sign * family, concentration)
            block = cut(block, pole, 0.5 * span, slot)
    return block


def spacings(rng, extent, mean):
    """Joint positions of one set across an extent: gaps drawn from a negative exponential of the given mean (Priest and
    Hudson 1976), each at least LEAST_SPACING_SHARE of the mean, so no sliver forms; returns offsets from the centre."""
    found, position = [], -0.5 * extent + mean * rng.uniform()
    while position < 0.5 * extent:
        found.append(position)
        position += max(rng.exponential(mean), LEAST_SPACING_SHARE * mean)
    return found


def joint_cells(solid, rng, spacing, concentration, slot, min_size=0.0):
    """Cut a convex solid along three joint sets (family_poles, the given mean spacings along them, each joint's pole Fisher
    scattered) into the cells between them, at most MAX_CELLS; a joint ends at a cell it would leave a piece thinner than
    min_size in, as joints end against others."""
    centre = solid.centroid()
    extent = numpy.ptp(solid.used_points(), axis=0)
    cells = [solid]
    for family, mean in zip(family_poles(rng), spacing):
        for offset in spacings(rng, float(numpy.abs(extent @ family)), mean):
            pole = fisher_pole(rng, family, concentration)
            level = float(pole @ (centre + family * offset))
            following = []
            for cell in cells:
                parts = list(split(cell, pole, level, slot).values())
                whole = len(parts) == 2 and min(part.min_width() for part in parts) >= min_size
                following.extend(parts if whole else [cell])
            cells = following
            if len(cells) > MAX_CELLS:
                return cells[:MAX_CELLS]
    return cells
