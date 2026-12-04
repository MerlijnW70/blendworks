from ...core.limit_base import PROTOCOL, TIME, limit

MATTE_LEVEL = 0.5
NETWORK_SIDE = 1024
LEAST_REACH = 2.0
REACH_PER_NETWORK_PIXEL = 1.5
LEAST_EDGE_STRENGTH = 0.02
NORMAL_SPAN = 2
SHIFT_WINDOW = 9
MOST_SHIFT_DEVIATION = 1.0
SOFT_BAND = (0.1, 0.9)
BAND_STEPS = 4
LEAST_REGION_PIXELS = 16
LEAST_REGION_SHARE = 0.002
LOW_AGREEMENT = 0.9
SOFT_EDGE_PIXELS = 3.0
CROPPED_CONFIDENCE = 0.5
LEAST_PART_SCORE = 0.9
MOST_PARTS = limit("segment_parts", 16, "parts", PROTOCOL, "Named parts one call may ask for; each is one prompt to the part model and one mask file.")
MOST_PART_POINTS = limit("segment_part_points", 8, "points", PROTOCOL, "Points per part or object hint; more points make the part model spread over neighbours.")
LEAST_RUN_SECONDS = limit("segment_run_seconds_min", 10.0, "s", TIME, "Loading the two models alone takes a few seconds.")
MOST_RUN_SECONDS = limit("segment_run_seconds", 1500.0, "s", TIME, "Seconds the models may run before they are stopped; a large photograph on a slow CPU takes minutes.")
DEFAULT_RUN_SECONDS = 300.0
OUTPUT_TAIL = 2000
NAME_CHARACTERS = limit("segment_name_characters", 48, "characters", PROTOCOL, "A part name becomes the name of its mask file.")
