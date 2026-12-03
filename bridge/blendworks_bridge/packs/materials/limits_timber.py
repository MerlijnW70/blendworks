from ...core.limit_base import PHYSICAL, limit

FIGURE = limit("wood_figure", 2.0, "", PHYSICAL, "Figure is a multiple of the measured ring and ray contrast; twice the measured is already the wildest burr.")
LEAST_STAIN_COATS = limit("stain_coats_min", 0.25, "", PHYSICAL, "A stain thinned to a quarter of its strength is the palest wash a maker wipes on; thinner leaves no even colour.")
STAIN_COATS = limit("stain_coats", 4.0, "", PHYSICAL, "Each wiped coat of stain adds about the same dye; past four coats the surface cells hold no more and the colour stops deepening.")
