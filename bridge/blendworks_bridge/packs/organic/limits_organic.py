from ...core.limit_base import MEMORY, PHYSICAL, PROTOCOL, TIME, limit

LEAST_RESOLUTION = limit("organic_resolution_min", 32, "voxels", PHYSICAL, "Below 32 voxels on the longest side no operation keeps its shape.")
MOST_RESOLUTION = limit("organic_resolution", 1024, "voxels", MEMORY, "Voxels along the longest side of the distance field; flat or slender parts reach it before the voxel total.")
MOST_VOXELS = limit("organic_voxels", 256 ** 3, "voxels", MEMORY, "Voxels of one distance field; 256 cubed holds about 600 MB of fields.")
DEFAULT_RESOLUTION = 160
LEAST_TRIANGLES = limit("organic_triangles_min", 500, "triangles", PHYSICAL, "Fewer triangles cannot hold a finished organic form.")
MOST_TRIANGLES = limit("organic_triangles", 400_000, "triangles", MEMORY, "Triangles one finished part may keep after decimation.")
DEFAULT_TRIANGLES = 40_000
MOST_OPERATIONS = limit("organic_operations", 64, "operations", PROTOCOL, "Operations one call applies in order; finish a part again for more.")
MOST_CURVE_POINTS = limit("organic_curve_points", 256, "points", PROTOCOL, "Points of one ridge, relief or groove curve before it is smoothed and resampled.")
MOST_PROFILE_POINTS = limit("organic_profile_points", 64, "values", PROTOCOL, "Profile values one curve may spread along its length.")
MOST_PROFILE_SCALE = limit("organic_profile_scale", 10.0, "", PHYSICAL, "A profile scales a height, width or depth by at most ten along its curve.")
MOST_KEEPS = limit("organic_keeps", 64, "regions", PROTOCOL, "Extra regions one call keeps as they are, besides the recorded connections.")
MOST_SMOOTH_ROUNDS = limit("organic_smooth_rounds", 200, "rounds", TIME, "Smoothing rounds of one operation; the field is relaxed once per round.")
DEFAULT_LOCK_MARGIN = 0.002
DEFAULT_CLEARANCE = 0.0005
