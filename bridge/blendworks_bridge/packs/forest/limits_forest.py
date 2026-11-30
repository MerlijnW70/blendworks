"""Limits of the distant forest and its impostors."""
from ...core.limit_base import MEMORY, PHYSICAL, PROTOCOL, TIME, limit

MAX_FOREST_TREES = limit("forest_trees", 200_000, "trees", MEMORY,
                         "Near trees are linked instances (about 300 bytes each) and impostor cards four vertices "
                         "each; 200 000 of them stay under 100 MB.")
MAX_FOREST_VARIANTS = limit("forest_variants", 12, "trees", TIME,
                            "Each variant is a whole tree that is grown, meshed, leafed and baked into an atlas, "
                            "several seconds each.")
MAX_IMPOSTOR_FRAMES = limit("impostor_frames", 16, "frames", MEMORY,
                            "A 16 by 16 atlas of views is 256 directions, 8 degrees apart over the upper hemisphere.")
MAX_IMPOSTOR_PIXELS = limit("impostor_pixels", 512, "px", MEMORY,
                            "Frame size; a 16 by 16 atlas of 512 px frames is 8192 px square, the image limit.")
LEAST_IMPOSTOR_PIXELS = limit("impostor_pixels_min", 16, "px", PHYSICAL,
                              "A view smaller than 16 px loses the crown's outline; cards that small are canopy.")
MAX_FOREST_BAND = limit("forest_band", 0.5, "", PHYSICAL,
                        "A switch band of half its distance each way already spans a factor of three in distance.")
MAX_PROTOCOL_SPECIES = limit("forest_species", 6, "species", PROTOCOL,
                             "Blendworks grows six tree species: oak, birch, pine, willow, maple and olive.")
CARD_PIXELS = limit("forest_card_pixels", 48, "px", PHYSICAL,
                    "A tree under about 48 px tall shows no branch an impostor card loses, so it turns into a card there.")
CANOPY_PIXELS = limit("forest_canopy_pixels", 3, "px", PHYSICAL,
                      "A tree under 3 px tall is one blur of crown, which the canopy surface draws.")
DISTANT_BARK_TRIANGLES = limit("distant_bark_triangles", 6000, "triangles", PHYSICAL,
                               "A distant forest's tree is at most a few hundred pixels tall; 6000 bark triangles keep its branches within a pixel.")
