from ..materials.phenology_grass import LEAF_TURNOVER

TILLERS = {"per_m2": 2000.0, "range": [2000.0, 4500.0],
           "source": "Matthew, Lemaire, Sackville Hamilton and Hernandez-Garay 1995, Annals of Botany 76: 579-587, tiller size/density "
                     "compensation in grass swards; lax, infrequently defoliated (hay) swards hold the fewest, largest tillers, 2000 to "
                     "4500 per m2, against 10000 to 30000 under hard grazing (Lemaire and Chapman 1996, The Ecology and Management of "
                     "Grazing Systems, CAB International, 3-36)"}
HAY_MEADOW_GRASSES = {"fine": 0.7, "broad": 0.3,
                      "source": "Rodwell 1992, British Plant Communities 3, MG5 Cynosurus cristatus-Centaurea nigra grassland: the fine-leaved "
                                "Festuca rubra, Agrostis capillaris, Cynosurus cristatus and Anthoxanthum odoratum make most of the grass "
                                "cover, about seven tenths, the broad-leaved Holcus lanatus and Dactylis glomerata the rest"}


def leaves_per_m2(share):
    return TILLERS["per_m2"] * share * LEAF_TURNOVER["live_leaves"]


def clumps_per_m2(share, blades_per_clump):
    return round(leaves_per_m2(share) / blades_per_clump, 3)
