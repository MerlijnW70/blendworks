import numpy

CLONE_PATCHES = {"spacing": 0.4, "intermingled": 0.3,
                 "source": "Thorhallsdottir 1990, Journal of Ecology 78: 884-908, the dynamics of a grassland community: the clonal grasses of a "
                           "mixed sward hold patches of decimetres, each species dominating its own and the others mixed through it"}
NEIGHBOURS = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
HASH_PRIMES = (73856093, 19349663, 83492791)


def hashed(cells, seed, salt):
    mixed = (cells[:, 0].astype(numpy.int64) * HASH_PRIMES[0]) ^ (cells[:, 1].astype(numpy.int64) * HASH_PRIMES[1]) ^ ((int(seed) * 7919 + salt) * HASH_PRIMES[2])
    mixed = (mixed ^ (mixed >> 13)) * 1274126177
    mixed = mixed ^ (mixed >> 16)
    return (mixed & 0xFFFFFF).astype(numpy.float64) / float(0x1000000)


def patch_sites(points, spacing, seed):
    scaled = numpy.asarray(points, dtype=float)[:, :2] / spacing
    base = numpy.floor(scaled).astype(numpy.int64)
    best = numpy.full(len(scaled), numpy.inf)
    owner = numpy.zeros((len(scaled), 2), dtype=numpy.int64)
    for dx, dy in NEIGHBOURS:
        cells = base + numpy.array([dx, dy])
        site = cells + numpy.column_stack([hashed(cells, seed, 1), hashed(cells, seed, 2)])
        distance = ((scaled - site) ** 2).sum(axis=1)
        closer = distance < best
        best = numpy.where(closer, distance, best)
        owner[closer] = cells[closer]
    return owner


def clone_variants(points, variants, seed, rng, patches=CLONE_PATCHES):
    owner = patch_sites(points, patches["spacing"], seed)
    dominant = numpy.minimum((hashed(owner, seed, 3) * variants).astype(numpy.int64), variants - 1)
    mixed = rng.integers(0, variants, len(dominant))
    return numpy.where(rng.uniform(size=len(dominant)) < patches["intermingled"], mixed, dominant)
