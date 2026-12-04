from ...core.limit_base import MEMORY, PHYSICAL, PROTOCOL, limit

LEAST_STATIONS = limit("measure_stations_min", 3, "stations", PHYSICAL, "A measured profile needs both ends and at least one station between them.")
MOST_STATIONS = limit("measure_stations", 64, "stations", PROTOCOL, "Stations wood_turn and lathe take in one call.")
MORE_VIEWS = limit("measure_more_views", 7, "photographs", PROTOCOL, "Photographs averaged with the first one in one call, eight in all.")
LEAST_PATH_POINTS = limit("measure_path_points_min", 2, "points", PHYSICAL, "A path along a member runs from its start to its end.")
MOST_PATH_POINTS = limit("measure_path_points", 32, "points", PROTOCOL, "Guide points along a bent part, from its start through its bends to its end.")
MOST_SPANS = limit("measure_spans", 16, "spans", PROTOCOL, "Sections named along one turned part: pommels, square blocks, octagonal spans.")
LEAST_CROP = limit("measure_crop_min", 16, "px", PHYSICAL, "A part narrower than about 16 px in the photograph has no measurable profile.")
MOST_CROP_PIXELS = limit("measure_crop_pixels", 6_000_000, "px", MEMORY, "Pixels one crop may hold; the segmentation keeps several float copies of it.")
LEAST_KNOWN = limit("measure_known_min", 0.001, "m", PHYSICAL, "A known dimension under a millimetre cannot scale a photograph.")
MOST_KNOWN = limit("measure_known", 20.0, "m", PHYSICAL, "Made parts measured this way are shorter than about 20 m.")
MOST_OUTLINE_POINTS = limit("measure_outline_points", 400, "points", PROTOCOL, "Outline points a sawn part returns.")
MOST_REGIONS = limit("measure_fidelity_regions", 24, "regions", PROTOCOL, "Bands or parts one fidelity score reports on their own.")
