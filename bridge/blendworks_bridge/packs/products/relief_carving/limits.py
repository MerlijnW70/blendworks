from ....core.limit_base import PHYSICAL, PROTOCOL, MEMORY, limit

LEAST_RINGS = limit("relief_rings_min", 1, "rings", PHYSICAL, "A rosette has at least one ring of petals round its centre.")
MOST_RINGS = limit("relief_rings", 4, "rings", PHYSICAL, "Carved rosettes step up in at most four rings of petals before the rings are too narrow to set in.")
LEAST_PETALS = limit("relief_petals_min", 4, "petals", PHYSICAL, "Fewer than four petals a ring no longer close round the centre as a rosette.")
MOST_PETALS = limit("relief_petals", 24, "petals", PHYSICAL, "Past 24 petals a ring the petals are narrower than a carving gouge.")
LEAST_LEAVES = limit("relief_leaves_min", 4, "leaves", PHYSICAL, "An acanthus rosette spreads at least four leaves round its flower.")
MOST_LEAVES = limit("relief_leaves", 8, "leaves", PHYSICAL, "More than eight acanthus leaves round one flower crowd out their lobes.")
LEAST_LOBES = limit("relief_lobes_min", 3, "lobes", PHYSICAL, "An acanthus leaf shows at least three lobes a side.")
MOST_LOBES = limit("relief_lobes", 7, "lobes", PHYSICAL, "Carved acanthus leaves show at most seven lobes a side.")
LEAST_FLOWER_RINGS = limit("relief_flower_rings_min", 1, "rings", PHYSICAL, "The flower at the heart of an acanthus rosette has at least one ring of petals.")
MOST_FLOWER_RINGS = limit("relief_flower_rings", 2, "rings", PHYSICAL, "The flower at the heart of an acanthus rosette has one or two rings of petals.")
LEAST_DRAFT = limit("relief_draft_min", 2.0, "degrees", PHYSICAL, "A set-in wall leans at least 2 degrees off vertical so the gouge never undercuts it.")
MOST_DRAFT = limit("relief_draft", 10.0, "degrees", PHYSICAL, "A set-in wall leaning more than 10 degrees reads as a bevel, not a set-in cut.")
MOST_DEPTH = limit("relief_depth", 0.04, "m", PHYSICAL, "Furniture relief panels are grounded at most 40 mm deep.")
LEAST_SWEEP = limit("relief_sweep_min", 2, "", PHYSICAL, "Sweep 2 is the flattest gouge in the Sheffield list; 1 is a chisel.")
MOST_SWEEP = limit("relief_sweep", 9, "", PHYSICAL, "Sweep 9 is a half circle; deeper sweeps are veiners and fluters, not grounding or modelling gouges.")
LEAST_GOUGE = limit("relief_gouge_min", 0.002, "m", PHYSICAL, "Carving gouges are made from 2 mm wide.")
MOST_GOUGE = limit("relief_gouge", 0.04, "m", PHYSICAL, "Carving gouges are made up to about 40 mm wide.")
LEAST_TRIANGLES = limit("relief_triangles_min", 5000, "triangles", MEMORY, "Below 5,000 triangles no motif keeps its petals and set-in walls.")
MOST_TRIANGLES = limit("relief_triangles", 400_000, "triangles", MEMORY, "A single carved panel spends at most 400,000 triangles.")
FIELD_POINTS = limit("relief_field_points", 2, "points", PROTOCOL, "A rectangular field is given by two opposite corners.")
DEPTH_SHARE = 0.4
DEFAULT_TRIANGLES = 120_000

GOUGE_SOURCE = ("Sheffield sweep numbers run from 2 (nearly flat) to 9 (a half circle), each a segment of a circle (Pye, Woodcarving: Tools, Material and Equipment, 2002); "
                "the arc a sweep subtends is spread evenly between those ends")
SWEEP_ARC = {2: 20.0, 3: 40.0, 4: 60.0, 5: 80.0, 6: 100.0, 7: 125.0, 8: 150.0, 9: 180.0}
SETTING_IN_SOURCE = ("the outline is set in with gouges and a mallet straight down to the ground, the wall leaning a few degrees outwards so nothing is undercut "
                     "(Bridgewater, Carving Classical Styles in Wood, 2002; Onians, Essential Woodcarving Techniques, 1997)")
GROUNDING_SOURCE = ("the ground is lowered with a flat gouge in light overlapping strokes with the grain and left from the tool, each stroke a scoop about one gouge width long that starts at a steep crescent where the edge was driven in and runs out shallow and a few tenths of a millimetre deep "
                    "(Pye 2002; Onians 1997)")
SCALLOP_DEPTH = 0.00058
STROKE_LENGTH = (0.8, 1.4)
PUNCH_SOURCE = "a background punch about 1/16 in (1.5 mm) across is struck in overlapping blows to stipple the ground (Onians 1997)"
PUNCH_CELL = 0.0015
PUNCH_DEPTH = 0.00022
MODELLING_SOURCE = ("petals and lobes are modelled with gouges cutting along them from the tip towards the centre, each cut leaving a hollow facet the width of the gouge, "
                    "the last skimming cuts no more than a few tenths of a millimetre deep "
                    "(Pye, Woodcarving: Tools, Material and Equipment, 2002; Bridgewater 2002)")
FACET_DEPTH = 0.0003
VARIATION_SOURCE = "a carver lays the motif out by eye and dividers, so petals and lobes differ by up to about a tenth in width and length (estimate from carved rosettes)"
WIDTH_SPREAD = 0.1
LENGTH_SPREAD = 0.06
CREST_SPREAD = 0.06
EYE_SOURCE = "the eyes where acanthus lobes meet are bored with a small drill or a deep gouge before the lobes are modelled (Bridgewater 2002)"
DEPTH_SOURCE = "a relief panel keeps at least 60 percent of the board under its ground so it does not split or warp (estimate)"
UNDERCUT = "relief is carved without undercut: every wall leans outwards by its draft"
