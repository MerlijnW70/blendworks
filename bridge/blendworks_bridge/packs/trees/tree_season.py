"""A crown on the world's date: which leaf clusters still hang, how far each has coloured and how young its leaves are."""

import numpy

from ..materials.phenology_trees import TREE_SPECIES
from ..materials.phenology import of_scene

SPREAD = {
    "tree": 0.12, "cluster": 0.1, "sunlit": 0.25,
    "source": ("trees of one stand colour over about two weeks around their mean date (Delpierre et al. 2009; Archetti et al. 2013, "
               "colouring date SD 3-7 days), and sun-exposed outer leaves colour and drop first (Lee et al. 2003, Ecological Research 18)"),
}
YOUNG_SHIFT = 1.0


def crown_state(scene, species):
    rule = TREE_SPECIES.get(species)
    if rule is None or rule["habit"] != "deciduous":
        return None
    return of_scene(scene).tree(species)


class Crown:
    def __init__(self, sprays, autumn, fallen, young):
        self.sprays = sprays
        self.autumn = autumn
        self.fallen = fallen
        self.young = young

    def hanging(self):
        kept = numpy.nonzero(~self.fallen)[0]
        return Crown([self.sprays[index] for index in kept], self.autumn[kept], numpy.zeros(len(kept), dtype=bool), self.young)


def seasonal_crown(sprays, state, seed):
    count = len(sprays)
    if state is None or count == 0:
        return Crown(sprays, numpy.zeros(count), numpy.zeros(count, dtype=bool), 0.0)
    rng = numpy.random.default_rng([seed, 31])
    sunlit = numpy.array([spray.outer for spray in sprays], dtype=float)
    shift = rng.normal(0.0, SPREAD["tree"])
    jitter = rng.normal(0.0, SPREAD["cluster"], count)
    autumn = numpy.clip(state["colour"] + shift + SPREAD["sunlit"] * (sunlit - 0.5) + jitter, 0.0, 1.0) if state["colour"] > 0.0 else numpy.zeros(count)
    kept = int(round(state["leaves"] * count))
    order = numpy.argsort(autumn + SPREAD["sunlit"] * sunlit * (state["fallen"] > 0.0) + rng.uniform(0.0, 0.05, count), kind="stable")
    fallen = numpy.ones(count, dtype=bool)
    fallen[order[:kept]] = False
    return Crown(sprays, autumn, fallen, state["young"] * YOUNG_SHIFT)


def seasonal_twigs(scene, species):
    state = crown_state(scene, species)
    return "cards" if state is not None and state["leaves"] < 1.0 else "drop"
