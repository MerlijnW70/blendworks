"""Per-plant form: each clump's height, width, shoot count, lean and curvature drawn from its species' measured spread."""

import math

RANGE_SIGMAS = 2.0
RANGE_RULE = "a measured height range [low, high] is the mean plus and minus two standard deviations, the 95 % range field floras report"
CLUMP_SHARE = 0.5
CLUMP_RULE = "half the variance of shoot height lies between clumps (genets and microsites), half between shoots of one clump"
FORM_SPREAD = {
    "grass": {"width": 0.15, "blades": 0.35, "lean": 0.3, "curvature": 0.25,
              "source": "tiller number per plant CV 30-40 %, leaf width CV about 15 % within populations of meadow grasses (Grime, Hodgson and Hunt 2007; Lemaire and Chapman 1996)"},
    "culm": {"width": 0.15, "blades": 0.0, "lean": 0.3, "curvature": 0.25,
             "source": "as grass, one flowering stem per element (Grime, Hodgson and Hunt 2007)"},
    "tuft": {"width": 0.15, "blades": 0.35, "lean": 0.3, "curvature": 0.25,
             "source": "as grass (Grime, Hodgson and Hunt 2007)"},
    "sedge": {"width": 0.18, "blades": 0.4, "lean": 0.3, "curvature": 0.3,
              "source": "tussock leaf number and width of Carex acuta and C. elata (Jermy et al. 2007, Sedges of the British Isles)"},
    "reed": {"width": 0.2, "blades": 0.4, "lean": 0.35, "curvature": 0.3,
             "source": "Phragmites australis shoot density per clone patch CV about 40 %, leaf width CV about 20 % (Haslam 1972; Clevering and van der Toorn 2000, Aquatic Botany 68)"},
}
SMALLEST_FACTOR = 0.35
FORM_SEED = 0x50F7
LARGEST_FACTOR = 2.2


def factor(rng, spread):
    return min(LARGEST_FACTOR, max(SMALLEST_FACTOR, rng.normal(1.0, spread)))


def height_spread(p):
    low, high = p["height"]
    middle = 0.5 * (low + high)
    return middle, (high - low) / (2.0 * RANGE_SIGMAS)


def plant_height(p, rng):
    middle, sigma = height_spread(p)
    return max(p["height"][0] * SMALLEST_FACTOR, rng.normal(middle, sigma))


def varied_params(params, kind, rng):
    spread = FORM_SPREAD[kind]
    middle, sigma = height_spread(params)
    centre = max(middle * SMALLEST_FACTOR, middle + rng.normal(0.0, sigma * math.sqrt(CLUMP_SHARE)))
    half = RANGE_SIGMAS * sigma * math.sqrt(1.0 - CLUMP_SHARE)
    changed = dict(params)
    changed["height"] = [round(max(centre * SMALLEST_FACTOR, centre - half), 5), round(centre + half, 5)]
    changed["blades"] = max(1, int(round(params["blades"] * factor(rng, spread["blades"]))))
    changed["width"] = round(params["width"] * factor(rng, spread["width"]), 6)
    changed["lean"] = round(min(89.0, params["lean"] * factor(rng, spread["lean"])), 4)
    changed["curvature"] = round(min(1.0, params["curvature"] * factor(rng, spread["curvature"])), 4)
    return changed
