"""Limits of the cloth and fabric tools."""
from ...core.limit_base import PHYSICAL, TIME, limit

FINEST_CLOTH_SPACING = limit("cloth_spacing_min", 0.003, "m", TIME,
                             "Cloth vertices closer than 3 mm resolve folds finer than any fabric makes, at a cost that "
                             "grows with the fourth power of the refinement.")
COARSEST_CLOTH_SPACING = limit("cloth_spacing", 0.1, "m", PHYSICAL,
                               "A cloth cell over 10 cm cannot bend into the folds even a stiff rug or denim forms.")
LARGEST_CLOTH = limit("cloth_size", 6.0, "m", PHYSICAL,
                      "A 6 m side covers the largest bedspread, curtain drop or rug; the vertex limit still caps the mesh.")
MOST_CLOTH_VERTICES = limit("cloth_vertices", 60_000, "vertices", TIME,
                            "About 60 000 cloth vertices settle in minutes on one CPU; larger sheets go in pieces or at a coarser spacing.")
LONGEST_SETTLE = limit("cloth_seconds", 30.0, "s", PHYSICAL,
                       "Cloth time to settle: a dropped tablecloth or a hanging curtain comes to rest within seconds; "
                       "30 s allows a slow swing to die out.")
CLOTH_TIME_LIMIT = limit("cloth_time_limit", 1200.0, "s", TIME,
                         "Wall time one settle may take before it is refused; the command's slow timeout is 1800 s.")
MOST_DENT = limit("cushion_dent", 0.2, "m", PHYSICAL, "A dent deeper than 20 cm goes through any cushion.")
MOST_PRESSURE = limit("cushion_pressure", 5_000.0, "Pa", PHYSICAL,
                      "Fill pressure of a cushion: a few hundred pascals for a soft one; 5 kPa is an air mattress.")
SHORTEST_SETTLE = limit("cloth_seconds_min", 0.5, "s", PHYSICAL,
                        "Half a second of cloth time is the least in which dropped cloth can come to rest.")
LEAST_CLOTH_TIME = limit("cloth_time_limit_min", 1.0, "s", TIME,
                         "A settle needs at least a second of wall time to set up its constraints and measure its pace.")
WIDEST_HEM = limit("hem_width", 0.2, "m", PHYSICAL, "Hems of household textiles are under 20 cm, even a curtain's weighted hem.")
LEAST_PRESSURE = limit("cushion_pressure_min", 10.0, "Pa", PHYSICAL,
                       "Below 10 Pa a cushion's fill cannot hold up its own cover against gravity.")
LEAST_FULLNESS = limit("curtain_fullness_min", 1.0, "", PHYSICAL, "Fullness 1 is a flat panel as wide as its stretch of rod.")
MOST_FULLNESS = limit("curtain_fullness", 3.0, "", PHYSICAL, "Triple fullness is the most a ring or pleat heading gathers.")
MOST_CURL = limit("rug_curl", 0.2, "m", PHYSICAL, "A rug corner remembered 20 cm up has been rolled hard; more is a rolled rug, not a curl.")
COARSEST_SAMPLE_SPACING = limit("drape_sample_spacing", 0.015, "m", PHYSICAL,
                                "A 300 mm drape specimen needs cells under 15 mm to resolve its six to ten folds.")
LEAST_PROJECTION = limit("rod_projection_min", 0.05, "m", PHYSICAL,
                         "A curtain rod bracket stands at least 5 cm off the wall, or the rings rub on it.")
MOST_PROJECTION = limit("rod_projection", 0.3, "m", PHYSICAL,
                        "Brackets project 8 to 15 cm; 30 cm clears a deep sill or a radiator, more needs a ceiling track.")
