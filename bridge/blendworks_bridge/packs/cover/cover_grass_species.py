FLORA = "Hubbard 1984, Grasses, 3rd edition, Penguin; Stace 2010, New Flora of the British Isles, 3rd edition"
LEAF_LENGTH_SOURCE = "leaf_length: blade length plus the free part of the sheath, from the leaf-blade lengths of the same floras"
FOLD_SOURCE = "fold: V fold as a share of the half width from the leaf blade descriptions: Festuca rubra folded or inrolled, Dactylis glomerata keeled and folded in the shoot, the rest flat (Hubbard 1984)"
GRASS_SPECIES = {
    "festuca_rubra": {"leaf_length": [0.08, 0.25], "fold": 0.8, "leaf_width": 0.001, "culm": [0.3, 0.7], "head": "panicle", "head_length": [0.04, 0.12], "spread": 18.0, "whorls": 5, "branches": 2, "spikelets": 3,
                      "spikelet": 0.009, "awn": 0.002, "head_color": [0.12, 0.14, 0.07], "source": FLORA + ": leaves bristle-like, folded, 0.5-1.5 mm; panicle 3-15 cm, narrow; spikelets 7-10 mm, green or purplish; lemmas with awns up to 3 mm"},
    "agrostis_capillaris": {"leaf_length": [0.05, 0.18], "fold": 0.1, "leaf_width": 0.003, "culm": [0.25, 0.6], "head": "panicle", "head_length": [0.05, 0.15], "spread": 45.0, "whorls": 6, "branches": 4, "spikelets": 4,
                            "spikelet": 0.003, "head_color": [0.14, 0.08, 0.1], "source": FLORA + ": leaves 1-5 mm; panicle 1-20 cm, open, delicate, spreading; spikelets 2-3.5 mm, purplish brown"},
    "cynosurus_cristatus": {"leaf_length": [0.05, 0.16], "fold": 0.15, "leaf_width": 0.002, "culm": [0.2, 0.6], "head": "spike", "head_length": [0.03, 0.08], "spread": 0.0, "whorls": 16, "branches": 1, "spikelets": 1,
                            "spikelet": 0.004, "head_color": [0.2, 0.22, 0.1], "source": FLORA + ": leaves 1-4 mm; spike-like panicle 1-15 cm, one-sided; spikelets 3-6 mm, green"},
    "anthoxanthum_odoratum": {"leaf_length": [0.04, 0.15], "fold": 0.1, "leaf_width": 0.003, "culm": [0.2, 0.5], "head": "spike", "head_length": [0.02, 0.08], "spread": 0.0, "whorls": 12, "branches": 2, "spikelets": 1,
                              "spikelet": 0.008, "awn": 0.006, "head_color": [0.26, 0.24, 0.1], "source": FLORA + ": leaves 1.5-5 mm; spike-like panicle 1-12 cm, dense; spikelets 6-10 mm, green turning golden; awns of the sterile lemmas 6-9 mm"},
    "holcus_lanatus": {"leaf_length": [0.08, 0.25], "fold": 0.05, "leaf_width": 0.006, "culm": [0.3, 0.8], "head": "panicle", "head_length": [0.05, 0.15], "spread": 25.0, "whorls": 6, "branches": 3, "spikelets": 5,
                       "spikelet": 0.005, "head_color": [0.24, 0.18, 0.18], "source": FLORA + ": leaves 3-10 mm, softly hairy; panicle 3-20 cm, dense then spreading; spikelets 4-6 mm, pale green, whitish or pinkish purple"},
    "arrhenatherum_elatius": {"leaf_length": [0.15, 0.45], "fold": 0.1, "leaf_width": 0.007, "culm": [0.6, 1.2], "head": "panicle", "head_length": [0.1, 0.25], "spread": 30.0, "whorls": 6, "branches": 3, "spikelets": 3,
                              "spikelet": 0.009, "awn": 0.015, "head_color": [0.24, 0.25, 0.16], "source": FLORA + ": leaves 4-10 mm; panicle 10-30 cm, loose, nodding; spikelets 7-11 mm, green or purplish, shining; lower floret with a bent awn 10-20 mm"},
    "dactylis_glomerata": {"leaf_length": [0.15, 0.45], "fold": 0.35, "leaf_width": 0.007, "culm": [0.4, 1.0], "head": "clusters", "head_length": [0.05, 0.15], "spread": 35.0, "whorls": 3, "branches": 1, "spikelets": 8,
                           "spikelet": 0.006, "head_color": [0.16, 0.18, 0.09], "source": FLORA + ": leaves 2-14 mm; panicle 3-30 cm, spikelets in dense one-sided clusters at the branch tips; spikelets 5-9 mm, green or purplish"},
}
SPECIES = tuple(GRASS_SPECIES)


def species_for(names, index):
    return names[index % len(names)]


def species_params(params, name):
    species = GRASS_SPECIES[name]
    changed = dict(params, width=species["leaf_width"], fold=species["fold"], height=list(species["leaf_length"]))
    changed["species"] = [name]
    return changed


def species_mean(names, key):
    return round(sum(GRASS_SPECIES[name][key] for name in names) / len(names), 5)


def species_range(names, key):
    return [round(sum(GRASS_SPECIES[name][key][0] for name in names) / len(names), 4), round(sum(GRASS_SPECIES[name][key][1] for name in names) / len(names), 4)]
