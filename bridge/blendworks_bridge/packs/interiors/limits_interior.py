"""Limits of the interior tools: rooms, openings, joinery, finishes, stairs and daylight."""
from ...core.limit_base import PHYSICAL, TIME, limit

MOST_ROOMS = limit("rooms", 32, "rooms", TIME,
                   "Every room adds a ring of walls to one boolean union; 32 rooms make a large house floor.")
FEWEST_PLAN_POINTS = limit("plan_points_min", 3, "points", PHYSICAL, "A floor plan polygon needs at least three corners.")
MOST_PLAN_POINTS = limit("plan_points", 256, "points", TIME,
                         "Each corner adds a wall segment; 256 corners describe any room, curved bays included.")
MOST_OPENINGS = limit("openings", 128, "openings", TIME,
                      "Each opening is one cutter in the wall boolean; 128 cover every window and door of a large floor.")
LOWEST_CEILING = limit("ceiling_height_min", 1.8, "m", PHYSICAL,
                       "Below 1.8 m a person cannot stand: attics and cellars, not rooms.")
HIGHEST_CEILING = limit("ceiling_height", 12.0, "m", PHYSICAL,
                        "Halls and churches reach 12 m; higher spaces are not built by a room shell.")
THINNEST_WALL = limit("wall_thickness_min", 0.05, "m", PHYSICAL,
                      "A 50 mm board partition is the thinnest wall that stands on its own.")
THICKEST_WALL = limit("wall_thickness", 1.5, "m", PHYSICAL, "Castle and church walls reach 1.5 m; nothing thicker encloses a room.")
THINNEST_SLAB = limit("slab_thickness_min", 0.02, "m", PHYSICAL, "A floor or ceiling thinner than 20 mm lets light through its edges.")
THICKEST_SLAB = limit("slab_thickness", 1.0, "m", PHYSICAL, "Floor slabs stay under one metre.")
NARROWEST_OPENING = limit("opening_width_min", 0.2, "m", PHYSICAL, "A slit window 200 mm wide is the narrowest opening built.")
WIDEST_OPENING = limit("opening_width", 12.0, "m", PHYSICAL, "A glazed wall 12 m wide is the widest opening one lintel spans.")
LOWEST_OPENING = limit("opening_height_min", 0.2, "m", PHYSICAL, "A 200 mm high window is a slot; lower is a vent.")
MOST_GLAZING_BARS = limit("glazing_bars", 12, "bars", PHYSICAL,
                          "Twelve bars a way make panes of 100 mm in a large sash, the smallest panes of Georgian windows.")
MOST_SASHES = limit("sashes", 8, "sashes", PHYSICAL, "Eight sashes side by side make a long window band.")
THINNEST_PROFILE = limit("joinery_profile_min", 0.02, "m", PHYSICAL,
                         "A frame or sash member under 20 mm cannot hold glass; steel windows start there.")
THICKEST_PROFILE = limit("joinery_profile", 0.3, "m", PHYSICAL, "Frame members wider than 300 mm are walls, not joinery.")
WIDEST_STAIR = limit("stair_width", 6.0, "m", PHYSICAL, "Monumental stairs reach 6 m; wider flights are terraces.")
NARROWEST_STAIR = limit("stair_width_min", 0.5, "m", PHYSICAL, "A stair under 500 mm wide is a ladder.")
HIGHEST_STAIR = limit("stair_rise_total", 8.0, "m", PHYSICAL,
                      "A flight pair rising more than 8 m crosses two storeys; build one stair per storey.")
LOWEST_STAIR = limit("stair_rise_total_min", 0.3, "m", PHYSICAL, "Under 300 mm two steps or a ramp do; a stair needs more.")
SMALLEST_FINISH_ELEMENT = limit("finish_element_min", 0.01, "m", PHYSICAL,
                                "Mosaic tiles and parquet fillets of 10 mm are the smallest laid elements.")
LARGEST_FINISH_ELEMENT = limit("finish_element", 3.5, "m", PHYSICAL,
                               "Wide planks reach 3.5 m long and porcelain slabs 3.2 m; longer elements are not laid.")
WIDEST_JOINT = limit("finish_joint", 0.02, "m", PHYSICAL, "Grout joints of 20 mm are the widest for rustic tiles.")
MOST_FINISH_ELEMENTS = limit("finish_elements", 60_000, "elements", TIME,
                             "Each element is a small mesh island; 60 000 mosaic tiles take seconds to build.")
FEWEST_DAYLIGHT_RAYS = limit("daylight_rays_min", 16, "rays", PHYSICAL,
                             "Fewer than 16 hemisphere rays per point miss a window seen at a narrow angle.")
MOST_DAYLIGHT_RAYS = limit("daylight_rays", 4096, "rays", TIME,
                           "Each ray is one scene cast per grid point; 4096 rays settle the sky component to 1 %.")
DAYLIGHT_GRID = limit("daylight_grid", 1.0, "m", PHYSICAL,
                      "EN 17037 measures on a grid finer than 1 m; a coarser grid misses the window zone.")
FINEST_DAYLIGHT_GRID = limit("daylight_grid_min", 0.1, "m", TIME, "A 100 mm grid already resolves a sun patch's edge.")
MOST_WEAR_PATHS = limit("wear_paths", 16, "paths", PHYSICAL, "Sixteen walking lines cover every route through a room.")
MOST_PATH_POINTS = limit("wear_path_points", 64, "points", PHYSICAL, "A walking line bends at most 64 times in a room.")
THINNEST_PANE = limit("glass_pane_min", 0.002, "m", PHYSICAL, "Picture glass of 2 mm is the thinnest pane in a window.")
THICKEST_PANE = limit("glass_pane", 0.012, "m", PHYSICAL, "Laminated safety panes reach 12 mm; thicker glass is structural.")
NARROWEST_CAVITY = limit("glass_cavity_min", 0.004, "m", PHYSICAL, "Slim heritage units keep a 4 mm cavity.")
WIDEST_CAVITY = limit("glass_cavity", 0.03, "m", PHYSICAL, "Past 30 mm convection in the cavity undoes the insulation (EN 673).")
LOWEST_HANDLE = limit("handle_height_min", 0.5, "m", PHYSICAL, "Handles lower than 0.5 m are out of reach standing.")
HIGHEST_HANDLE = limit("handle_height", 1.5, "m", PHYSICAL, "Handles above 1.5 m are out of reach for many adults.")
THICKEST_LEAF = limit("door_leaf", 0.1, "m", PHYSICAL, "Fire and security leaves reach 100 mm.")
MOST_PANELS = limit("door_panels", 6, "panels", PHYSICAL, "Six panels one above the other is the most a leaf carries.")
MOST_GARDEN_TREES = limit("garden_trees", 4, "trees", TIME, "Four grown trees frame the view from a window; more are a woodland.")
MOST_LAWN_ELEMENTS = limit("lawn_elements", 5_000_000, "elements", TIME,
                            "Five million grass tufts cover a garden densely; the cover itself caps them further by the memory of the machine.")
