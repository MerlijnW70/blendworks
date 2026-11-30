"""The ground contract: packs provide named fields over the ground and every pack samples them here, never in another pack."""

from dataclasses import dataclass, field

import numpy

from .errors import FAILED, BridgeError, bad_args

FIELDS = {
    "height": "terrain",
    "water_depth": "liquids",
    "sediment_grain": "terrain",
    "current": "terrain",
}
MASK_MODES = ("avoid", "shore", "ignore")
WATERLINE_EDGE = 0.15
FINEST_GRAIN = 0.004
COARSEST_GRAIN = 256.0
SEDIMENT_CLASSES = {"mud": (FINEST_GRAIN, 0.0625), "sand": (0.0625, 2.0), "gravel": (2.0, 64.0), "cobble": (64.0, COARSEST_GRAIN)}


@dataclass(frozen=True)
class GroundMaterial:
    surface_node: str
    base_node: str
    source_property: str
    forest_attribute: str
    water_attribute: str


GROUND_MATERIAL = GroundMaterial("dl_surface", "dl_base", "blendworks_continues", "dl_forest", "dl_water")


@dataclass(frozen=True)
class FieldProvider:
    field: str
    pack: str
    compute: object
    needs: tuple = ()


@dataclass
class Site:
    scene: object = None
    depsgraph: object = None
    target: object = None
    reach: float = 0.0
    surfaces: tuple = ()
    surface: object = None
    memo: dict = field(default_factory=dict)


class MissingField(BridgeError):
    def __init__(self, name):
        super().__init__(FAILED, f"no pack provides the ground field {name}; the {FIELDS[name]} pack provides it when it loads")
        self.field = name


class FieldCycle(BridgeError):
    def __init__(self, chain):
        super().__init__(FAILED, f"the ground fields depend on each other in a cycle: {' -> '.join(chain)}")
        self.chain = tuple(chain)


PROVIDERS = {}


def known(name):
    if name not in FIELDS:
        raise bad_args(f"{name} is no ground field; the fields are {', '.join(sorted(FIELDS))}")
    return name


def provide(name, pack, compute, needs=()):
    PROVIDERS[known(name)] = FieldProvider(name, pack, compute, tuple(known(need) for need in needs))
    return compute


def provider(name):
    found = PROVIDERS.get(known(name))
    if found is None:
        raise MissingField(name)
    return found


def resolution(names, given=()):
    done, path, order = set(given), [], []

    def visit(name):
        if name in done:
            return
        if name in path:
            raise FieldCycle(path[path.index(name):] + [name])
        found = provider(name)
        path.append(name)
        for need in found.needs:
            visit(need)
        path.pop()
        done.add(name)
        order.append(found)

    for name in names:
        visit(name)
    return order


def sample(points, names, site, given=None):
    values = dict(given or {})
    for found in resolution(names, values):
        values[found.field] = found.compute(points, site, values)
    return {name: values[name] for name in names}


def corner_depth(target, surface, depsgraph, band=0.0):
    site = Site(depsgraph=depsgraph, target=target, reach=band + 2.0 * WATERLINE_EDGE + 1.0)
    depth = sample(None, ["water_depth"], site)["water_depth"]
    if depth is None:
        return None
    if len(depth) <= int(surface.vertex_ids.max()):
        raise bad_args(f"{target.name}'s modifiers change its vertices, so the liquid mask cannot read it")
    return depth[surface.vertex_ids]


def band(dry, mode, shore, edge=WATERLINE_EDGE, depth=0.0):
    if mode == "ignore":
        return numpy.ones(len(dry))
    if mode == "avoid":
        return numpy.clip(dry / max(edge, 1e-6), 0.0, 1.0)
    rising = numpy.clip((dry + depth) / max(min(edge, shore * 0.25), 1e-6), 0.0, 1.0)
    falling = numpy.clip((shore - dry) / max(edge, 1e-6), 0.0, 1.0)
    return rising * falling


def mask(corners, surface, triangle, weights, mode, shore, edge=WATERLINE_EDGE, depth=0.0):
    if corners is None or mode == "ignore":
        return numpy.ones(len(triangle))
    return band(-surface.interpolate(corners, triangle, weights), mode, shore, edge, depth)


def grain_field(millimetres):
    phi = -numpy.log2(numpy.asarray(millimetres, dtype=float))
    return numpy.clip((8.0 - phi) / 16.0, 0.0, 1.0)


def grain_of_field(values):
    return 2.0 ** (numpy.asarray(values, dtype=float) * 16.0 - 8.0)
