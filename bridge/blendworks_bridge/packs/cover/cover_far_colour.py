"""The colour of a ground cover class seen from afar, where its single elements merge into one surface. class_appearance
is the one place the far ground takes its colour from: standing kinds (grass, tuft, sedge) are the canopy colour of
cited grass leaves with their dry share as straw (leaf_optics.canopy_colour, the colour the near blades and the ground
layer share), flowers that canopy with their heads on top by the area the heads cover, fallen leaves and twigs the
canopy colour of litter, and pebbles and mounds their own colour. The probe (cover_far_probe) then fits it to the
scene's light."""

import math

import numpy

from ..materials import leaf_optics
from .cover_kinds import BLADE_KINDS

BLADE_ROUGHNESS = 0.55
PETAL_ROUGHNESS = 0.45
LITTER_ROUGHNESS = 0.75
BASE_LEAF_SHARE = 0.5
LEAF_LITTER = ("leaf", "twig")


def mixed(first, second, share):
    return numpy.asarray(first[:3], dtype=float) * (1.0 - share) + numpy.asarray(second[:3], dtype=float) * share


def dry_share(params):
    """The share of a blade that is dry: blades with dry tips times the mean dry length."""
    return params["dry_tips"] * 0.5 * (params["dry_length"][0] + params["dry_length"][1])


def head_share(params):
    """(share of a flower's area seen from above that is its head, share of the head that is its disc)."""
    height = 0.5 * (params["height"][0] + params["height"][1])
    petals = params["petals"] * params["petal_length"] * params["petal_width"] * math.pi / 4.0
    disc = math.pi * params["centre_radius"] ** 2
    leaves = params["leaves"] * params["leaf_width"] * height * BASE_LEAF_SHARE + params["stem_width"] * height
    return (petals + disc) / max(petals + disc + leaves, 1e-12), disc / max(petals + disc, 1e-12)


def class_appearance(population):
    """(linear RGB, roughness) of the population's cover class seen from afar."""
    params = population["params"]
    kind = population["element"]
    if kind in BLADE_KINDS:
        return tuple(leaf_optics.canopy_colour("grass", dry_share(params))), BLADE_ROUGHNESS
    if kind == "flower":
        heads, disc = head_share(params)
        head = mixed(params["petal_color"], params["centre_color"], disc)
        colour = mixed(leaf_optics.canopy_colour("grass"), head, heads)
        return tuple(float(value) for value in colour), PETAL_ROUGHNESS
    if kind in LEAF_LITTER:
        return tuple(leaf_optics.canopy_colour("litter")), LITTER_ROUGHNESS
    return tuple(float(value) for value in params["color"][:3]), LITTER_ROUGHNESS
