from ....core.limit_base import PHYSICAL, PROTOCOL, limit

MOST_OPENINGS = limit("wood_pierce_openings", 200, "openings", PROTOCOL, "Openings one call may saw through a board; a pierced rose panel has well under 200 lights.")
LEAST_FOILS = limit("wood_tracery_foils_min", 3, "foils", PHYSICAL, "A foiled figure has at least three foils; two foils make no cusped opening.")
MOST_FOILS = limit("wood_tracery_foils", 12, "foils", PHYSICAL, "Past twelve foils or lights the cusps and bars of a carved circle are too small to cut.")
LEAST_BAR = limit("wood_pierce_bar_min", 0.003, "m", PHYSICAL, "A sawn bar under 3 mm breaks in carving and in use (Pye, Woodcarving, 2002).")
MOST_CUSP = limit("wood_tracery_cusp", 0.02, "m", PHYSICAL, "Cusp points are rounded by at most 20 mm; rounder tips are no longer cusps.")
MOST_EDGE = limit("wood_pierce_edge", 0.02, "m", PHYSICAL, "Chamfers and hollows on pierced work stay under 20 mm.")
MOST_OUTLINE_POINTS = limit("wood_pierce_outline_points", 1000, "points", PROTOCOL, "Points one pierced outline may have; every pair of its edges is checked for crossings.")
