"""Pits in rock: vesicles of basalt and solution pits of limestone, in clusters, of log-normal sizes, stretched along flow.

Sources (docs/research/rock-realism.md):
- Vesicle sizes in basalt are close to log-normal (Sarda and Graham 1990; Toramaru 1990), here a median radius and a log
  standard deviation; the logistic stands in for the normal quantile of a uniform draw (scale sqrt(3) / pi).
- Vesicles gather in clusters and layers where gas collected (vesicle cylinders and sheets, Goff 1996); sites are a
  Thomas process (Thomas 1949) approximated by thinning: a site on a jittered lattice keeps its pit with a chance that a
  cluster field of the stated length raises inside clusters and lowers between them, so the nearest-neighbour index of
  the pits falls below the 1 of a random pattern (Clark and Evans 1954).
- Lava flow shears vesicles into ellipsoids elongated along the flow, aspect ratios mostly 1.5 to 3 (Manga 1998); the flow
  runs along the object's x.
- Solution pits on limestone are millimetres to centimetres across (Ford and Williams 2007), less clustered.
"""
import math

LOGISTIC = math.sqrt(3.0) / math.pi
SITE_SPACING = 3.0
CLUSTER_CONTRAST = 3.0


def site_chance(table):
    """The chance a lattice site keeps its pit for the stated cover: cover over the mean pit area per site (a log-normal
    radius of median r and log deviation s has mean square r^2 exp(2 s^2)), sites SITE_SPACING radii apart."""
    spec = table["pits"]
    radius, spread = spec["size"], spec["spread"]
    mean_area = math.pi * radius * radius * math.exp(2.0 * spread * spread)
    return min(1.0, spec["cover"] * (SITE_SPACING * radius) ** 2 / mean_area)


def pits(graph, vector, table):
    """Relief and mask of the pits: bowls of log-normal radius (in lattice cells, SITE_SPACING median radii across) at
    sites kept by the cluster field, stretched along x.
    Returns the relief (negative in a pit, by the table's pit share) and the mask (1 inside a pit)."""
    spec = table["pits"]
    radius, spread = spec["size"], spec["spread"]
    stretch = spec["elongation"]
    flowing = graph.vector_math("MULTIPLY", vector, (1.0 / stretch, 1.0, 1.0))
    cells = graph.voronoi(flowing, 1.0 / (SITE_SPACING * radius))
    draws = graph.node("ShaderNodeSeparateColor", {"Color": cells.outputs["Color"]}).outputs
    odds = graph.math("DIVIDE", draws[1], graph.math("SUBTRACT", 1.0001, draws[1]))
    normal = graph.math("MULTIPLY", graph.math("LOGARITHM", graph.math("MAXIMUM", odds, 1e-6), math.e), LOGISTIC)
    size = graph.math("MULTIPLY", graph.math("EXPONENT", graph.math("MULTIPLY", normal, spread)), 1.0 / SITE_SPACING)
    size = graph.math("MINIMUM", size, 0.48)
    chance = site_chance(table)
    if spec["cluster"] > 0.0:
        field = graph.noise(flowing, 1.0 / spec["cluster"], detail=2.0, roughness=0.5).outputs["Factor"]
        chance = graph.math("MULTIPLY", graph.map_range(field, 0.5, 0.62, 0.0, CLUSTER_CONTRAST, "SMOOTHSTEP"), chance)
    kept = graph.math("LESS_THAN", draws[0], chance)
    reach = graph.math("DIVIDE", cells.outputs["Distance"], size)
    bowl = graph.map_range(reach, 0.0, 1.0, -1.0, 0.0, "SMOOTHSTEP")
    mask = graph.math("MULTIPLY", kept, graph.math("LESS_THAN", reach, 1.0))
    return graph.math("MULTIPLY", graph.math("MULTIPLY", bowl, kept), table["relief_share"]["pits"]), mask
