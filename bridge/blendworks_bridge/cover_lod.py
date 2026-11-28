"""Level of detail of ground cover by distance: how much of the cover the instances draw at each point, and the fades
that end the cover without a hard edge, towards the far limit and towards the open edges of the surface it covers. Where
the instances draw less than the whole cover, the ground material carries the rest (see cover_far)."""

import math

import numpy
from mathutils.kdtree import KDTree

FAR_FADE_START = 0.75
EDGE_STEP_SHARE = 0.25
SMALLEST_EDGE_STEP = 0.05
MOST_EDGE_SAMPLES = 400_000
LEAST_SINE = 0.02
LEAST_ELEVATION = math.radians(4.0)
THIN = (0.05, 0.95)


def smoothstep(values):
    u = numpy.clip(values, 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


def fade_out(values, start, end):
    """1 up to start, 0 from end, smoothstep between: a fade with zero slope at both ends."""
    if end <= start:
        return (values < end).astype(float)
    u = numpy.clip((values - start) / (end - start), 0.0, 1.0)
    return 1.0 - u * u * (3.0 - 2.0 * u)


def far_fade(distances, far):
    """The far limit as a band: full density up to FAR_FADE_START of far, none at far."""
    if far is None:
        return numpy.ones(len(distances))
    return fade_out(distances, FAR_FADE_START * far, far)


def drawn_share(population, falloff):
    """The share of the population's full cover its instances draw where the density falloff is falloff: the density
    share, times the area the widening of sparse far elements adds back."""
    falloff = numpy.clip(numpy.asarray(falloff, dtype=float), 0.0, 1.0)
    if not population.get("widen"):
        return falloff
    return numpy.minimum(1.0, falloff * population["max_widen"] ** 2)


def seeing_origin(view, points, sights):
    """Per point, the index of the nearest camera that sees it, which sees it in the most detail (sights: one function
    per camera giving 1 where it sees a point), or of the nearest camera or point where none does; the distances to
    every origin; and whether any camera sees the point (always, without sights)."""
    distances = numpy.stack([numpy.linalg.norm(points - origin, axis=1) for origin in view.origins])
    nearest = numpy.argmin(distances, axis=0)
    if not sights:
        return nearest, distances, numpy.ones(len(points), dtype=bool)
    seen = numpy.stack([sight(points) > 0.0 for sight in sights])
    anyone = seen.any(axis=0)
    nearest_seeing = numpy.argmin(numpy.where(seen, distances, numpy.inf), axis=0)
    return numpy.where(anyone, nearest_seeing, nearest), distances, anyone


def sine_towards(view, points, pick):
    gaps = numpy.stack([points - origin for origin in view.origins])[pick, numpy.arange(len(points))]
    return numpy.clip(-gaps[:, 2] / numpy.maximum(numpy.linalg.norm(gaps, axis=1), 1e-9), LEAST_SINE, 1.0)


def view_sines(view, points):
    """Sine of the angle at which the nearest camera or point looks down at each point; 1 without one."""
    if view.origin is None:
        return numpy.ones(len(points))
    distances = numpy.stack([numpy.linalg.norm(points - origin, axis=1) for origin in view.origins])
    return sine_towards(view, points, numpy.argmin(distances, axis=0))


def density_for_cover(share, overlap):
    """The density multiplier that leaves the given share of the population's cover as the camera sees it. overlap is
    the elements' footprint times their density divided by the sine of the view's elevation: by the gap fraction of a
    canopy (Beer-Lambert, as in Nilson 1971), the ground seen through it is exp(-overlap), longer slant paths through
    the layer hiding more. Fading this share, not the count, thins a dense cover visibly over the whole band."""
    share = numpy.clip(numpy.asarray(share, dtype=float), 0.0, 1.0)
    overlap = numpy.maximum(numpy.asarray(overlap, dtype=float), 1e-9)
    hidden = numpy.minimum(share * -numpy.expm1(-overlap), 1.0 - 1e-12)
    return numpy.where(share >= 1.0, 1.0, numpy.minimum(-numpy.log1p(-hidden) / overlap, 1.0))


def open_edges(surface):
    """The edges of the surface with one face only, as world-space segments."""
    ids = surface.vertex_ids
    pairs = numpy.concatenate([ids[:, [0, 1]], ids[:, [1, 2]], ids[:, [2, 0]]])
    corners = numpy.concatenate([surface.corners[:, [0, 1]], surface.corners[:, [1, 2]], surface.corners[:, [2, 0]]])
    keys = numpy.sort(pairs, axis=1)
    _, inverse, counts = numpy.unique(keys, axis=0, return_inverse=True, return_counts=True)
    single = counts[inverse.ravel()] == 1
    return corners[single]


class EdgeFade:
    """The share of ground covered towards the open edges of the covered surface, where the distance detail already
    thins the cover: it falls to 0 at an edge over a band of share times the distance beyond near (the full-density
    reach after the budget), so it ends without a hard edge, a far edge over a wider band than a nearer one, while a
    surface that ends within near keeps its full cover to the edge, as the scene's own border. With several cameras
    each point takes the band of the nearest camera that sees it, which sees it in the most detail; cover no camera
    sees is not faded. ground_cover fades only cover seen by a camera; with share 0 or without a centre the cover
    keeps full density to the edges."""

    def __init__(self, surface, view, share, sights=()):
        self.view = view
        self.share = share
        self.sights = list(sights)
        segments = open_edges(surface)
        self.tree = None
        self.gaps = None
        if len(segments) == 0 or share <= 0.0 or view.origin is None:
            return
        lengths = numpy.linalg.norm(segments[:, 1, :2] - segments[:, 0, :2], axis=1)
        step = max(SMALLEST_EDGE_STEP, EDGE_STEP_SHARE * self.smallest_band(segments), float(lengths.sum()) / MOST_EDGE_SAMPLES)
        counts = numpy.maximum(1, numpy.ceil(lengths / step).astype(int))
        starts = numpy.repeat(segments[:, 0, :2], counts, axis=0)
        ends = numpy.repeat(segments[:, 1, :2], counts, axis=0)
        offsets = numpy.concatenate([numpy.arange(count) / count for count in counts.tolist()])
        samples = starts + (ends - starts) * offsets[:, None]
        samples = numpy.concatenate([samples, segments[:, 1, :2]])
        self.tree = KDTree(len(samples))
        for index, (x, y) in enumerate(samples.tolist()):
            self.tree.insert((x, y, 0.0), index)
        self.tree.balance()
        self.step = step
        self.gaps = self.corner_gaps(surface)

    def smallest_band(self, segments):
        points = numpy.concatenate([segments[:, 0], segments[:, 1]])
        return self.share * max(float(self.reach(points).min()) - self.view.near, self.view.near)

    @property
    def active(self):
        return self.tree is not None

    def reach(self, points):
        pick, distances, _ = seeing_origin(self.view, points, self.sights)
        return distances[pick, numpy.arange(len(points))]

    def sines(self, points):
        """The view's elevation sine from the camera whose band the point takes."""
        return sine_towards(self.view, points, seeing_origin(self.view, points, self.sights)[0])

    def corner_gaps(self, surface):
        """Distance in metres from every triangle corner to the nearest open edge, found once per vertex."""
        ids = surface.vertex_ids.ravel()
        unique, first = numpy.unique(ids, return_index=True)
        points = surface.corners.reshape(-1, 3)[first]
        gaps = numpy.empty(len(unique))
        for index, (x, y) in enumerate(points[:, :2].tolist()):
            gaps[index] = self.tree.find((x, y, 0.0))[2]
        return gaps[numpy.searchsorted(unique, surface.vertex_ids)]

    def factors(self, gaps, points, factor):
        pick, distances, seen = seeing_origin(self.view, points, self.sights)
        near = factor * self.view.near
        bands = self.share * numpy.maximum(distances[pick, numpy.arange(len(points))] - near, 0.0)
        fade = smoothstep(numpy.divide(gaps, bands, out=numpy.ones(len(gaps)), where=bands > 0.0))
        return numpy.where(seen, fade, 1.0)

    def at(self, points, triangle, weights, factor):
        """The fade at points inside the given triangles, from the corner distances by the barycentric weights, with
        the full-density reach factor times near."""
        points = numpy.asarray(points, dtype=float).reshape(-1, 3)
        if self.tree is None or not len(points):
            return numpy.ones(len(points))
        gaps = numpy.einsum("ij,ij->i", self.gaps[triangle], weights)
        return self.factors(gaps, points, factor)

    def at_corners(self, surface, factor):
        if self.tree is None:
            return numpy.ones(surface.vertex_ids.shape)
        return self.factors(self.gaps.ravel(), surface.corners.reshape(-1, 3), factor).reshape(surface.vertex_ids.shape)

    def describe(self):
        if self.tree is None:
            return {"share": self.share, "open_edges": False}
        return {"share": self.share, "open_edges": True, "sample_step": round(self.step, 4)}


def view_direction(camera_origin, points, drawn):
    """Unit vector from the ground towards the camera where the cover thins out (drawn share inside THIN, or every
    point when none is), at least LEAST_ELEVATION above the ground."""
    band = (drawn > THIN[0]) & (drawn < THIN[1])
    chosen = points[band] if band.any() else points
    rays = numpy.asarray(camera_origin, dtype=float) - chosen
    flat = numpy.median(rays[:, :2], axis=0)
    heading = flat / max(float(numpy.linalg.norm(flat)), 1e-9)
    elevations = numpy.arctan2(rays[:, 2], numpy.maximum(numpy.linalg.norm(rays[:, :2], axis=1), 1e-9))
    elevation = max(float(numpy.median(elevations)), LEAST_ELEVATION)
    return numpy.array([heading[0] * math.cos(elevation), heading[1] * math.cos(elevation), math.sin(elevation)])
