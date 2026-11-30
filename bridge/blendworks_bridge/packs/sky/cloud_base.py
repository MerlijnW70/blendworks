"""Cumulus bases: the per-cloud condensation level, its undulation, the adiabatic rise of density and fractus below it.

Ranges and the observations they come from:
- Spread of base heights. The lifting condensation level rises about 125 m per kelvin of dew-point depression
  (Lawrence 2005, Bull. Amer. Meteor. Soc. 86, 225-233). The thermals that feed neighbouring clouds differ at the
  surface by a few tenths of a kelvin in temperature and dew point (Lenschow and Stephens 1980, J. Atmos. Sci. 37,
  2203-2216), so their bases differ by tens of metres: BASE_SPREAD is the standard deviation across clouds and
  BASE_RANGE, 2.5 of them, caps a single cloud's offset at about 100 m.
- Undulation. A base is lowest under the updraft core, where the air is moistest, and rises a few tens of metres
  towards the edges, where drier air mixes in (BASE_SAG); turbulent eddies a hundred metres across ripple it by
  about BASE_RIPPLE metres.
- Base transition. Liquid water grows linearly with height above the condensation level at the adiabatic rate, and
  extinction grows as liquid water to the power 2/3 at a fixed droplet number (Brenguier et al. 2000, J. Atmos. Sci.
  57, 803-821). With 300 droplets per cubic centimetre the extinction reaches the core value of fair-weather cumulus,
  about 0.035 per metre, some 40 to 60 m above the base: BASE_TRANSITION.
- Fractus. Ragged shreds (fractus, pannus) hang below some bases (WMO International Cloud Atlas, 2017): FRACTUS_SHARE
  of the clouds carry them, up to FRACTUS_DEPTH below the base, at a fraction of the core density.
- Rounding. The lower flanks of a heap round inwards to a base narrower than the cloud above it: BASE_ROUNDING of the
  thickness, inset by BASE_INSET of the footprint span.
"""

from . import cloud_noise

BASE_SPREAD = 40.0
BASE_RANGE = 100.0
BASE_SAG = 30.0
BASE_RIPPLE = 15.0
RIPPLE_GRAIN = 110.0
BASE_TRANSITION = 50.0
TRANSITION_POWER = 2.0 / 3.0
FRACTUS_SHARE = 0.3
FRACTUS_DEPTH = 120.0
FRACTUS_DENSITY = 0.35
FRACTUS_GRAIN = 70.0
FRACTUS_STRETCH = 3.0
FRACTUS_FILL = 0.62
BASE_ROUNDING = 0.25
BASE_INSET = 0.18
PER_CLOUD_FREQUENCY = 1.6
LOWEST = BASE_RANGE + BASE_SAG + 3.0 * BASE_RIPPLE + FRACTUS_DEPTH


def per_cloud(graph, u, v, layer, salt, frequency=PER_CLOUD_FREQUENCY):
    """A smooth noise at the scale of single clouds, in standard deviations of its measured distribution."""
    offset = cloud_noise.seed_offset(layer["seed"] + salt)
    point = graph.combine(graph.add(graph.mul(u, frequency), offset[0]), graph.add(graph.mul(v, frequency), offset[1]), offset[2])
    return cloud_noise.standard(graph, point, cloud_noise.SMOOTH)


def local_base(graph, position, u, v, share, layer):
    """Height of the base above the point, in metres: the layer base moved per cloud, lowered under the core, rippled
    (far parts leave out the ripple, which is smaller than their ray-marching step)."""
    offset = graph.maximum(graph.minimum(graph.mul(per_cloud(graph, u, v, layer, 41), BASE_SPREAD), BASE_RANGE), -BASE_RANGE)
    sag = graph.mul(graph.clamp01(share), BASE_SAG)
    if layer.get("far", False):
        return graph.add(graph.sub(offset, sag), layer["base"])
    salt = cloud_noise.seed_offset(layer["seed"] + 43)
    point = graph.vector("ADD", graph.vector("SCALE", position, None, 1.0 / RIPPLE_GRAIN), salt)
    ripple = graph.mul(cloud_noise.standard(graph, point, cloud_noise.RIPPLED), BASE_RIPPLE)
    return graph.add(graph.sub(graph.add(offset, ripple), sag), layer["base"])


def transition(graph, above):
    """Share of the core density at a height above the local base in metres: zero below, adiabatic growth to one."""
    return graph.power(graph.clamp01(graph.div(above, BASE_TRANSITION)), TRANSITION_POWER)


def inset(graph, above, layer):
    """How far, in shares of the footprint span, the flank is drawn in at a height above the local base: a quarter circle."""
    rounding = BASE_ROUNDING * layer["thickness"]
    t = graph.clamp01(graph.sub(1.0, graph.div(above, rounding)))
    circle = graph.math("SQRT", graph.maximum(graph.sub(1.0, graph.mul(t, t)), 0.0))
    return graph.mul(graph.sub(1.0, circle), BASE_INSET)


def fractus(graph, position, u, v, inside, above, layer):
    """Ragged shreds below the base of FRACTUS_SHARE of the clouds, stretched along the wind; a share of the core density."""
    chosen = graph.smooth(-0.15, 0.15, graph.sub(per_cloud(graph, u, v, layer, 59), cloud_noise.quantile_of(1.0 - FRACTUS_SHARE)))
    depth = graph.sub(0.0, above)
    hanging = graph.mul(graph.smooth(0.0, 12.0, depth), graph.sub(1.0, graph.smooth(FRACTUS_DEPTH * 0.4, FRACTUS_DEPTH, depth)))
    salt = cloud_noise.seed_offset(layer["seed"] + 61)
    x, y, z = graph.separate(position)
    along, across = cloud_noise.wind_frame(layer)
    a = graph.add(graph.mul(x, along[0]), graph.mul(y, along[1]))
    c = graph.add(graph.mul(x, across[0]), graph.mul(y, across[1]))
    grain = FRACTUS_GRAIN
    point = graph.combine(graph.add(graph.div(a, grain * FRACTUS_STRETCH), salt[0]), graph.add(graph.div(c, grain), salt[1]), graph.add(graph.div(z, grain), salt[2]))
    shreds = graph.smooth(FRACTUS_FILL, FRACTUS_FILL + 0.08, graph.noise(point, 1.0, 4.0, 0.6))
    return graph.mul(graph.mul(graph.mul(chosen, hanging), graph.mul(shreds, inside)), FRACTUS_DENSITY)
