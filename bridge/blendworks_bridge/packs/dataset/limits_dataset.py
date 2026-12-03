from ...core.limit_base import MEMORY, PHYSICAL, PROTOCOL, TIME, limit

MOST_FRAMES = limit("dataset_frames", 500, "frames", TIME, "Frames one call renders; each frame is a beauty render and a label render.")
MOST_VARIATIONS = limit("dataset_variations", 16, "variants", TIME, "Rebuilt variants of the labelled recipes one call renders, each with every frame.")
LEAST_SIZE = limit("dataset_size_min", 16, "px", PHYSICAL, "A frame narrower than 16 px holds no usable mask.")
MOST_SIZE = limit("dataset_size", 2048, "px", MEMORY, "Frame width or height; the label arrays keep several float copies of every pixel.")
LEAST_FOCAL = limit("dataset_focal_min", 8.0, "mm", PHYSICAL, "Shorter lenses than 8 mm on a 36 mm sensor bend straight lines past what a pinhole camera stores.")
MOST_FOCAL = limit("dataset_focal", 600.0, "mm", PHYSICAL, "Longest lens a sampled camera takes.")
STEEPEST_VIEW = limit("dataset_elevation", 89.0, "deg", PHYSICAL, "A sampled camera stops a degree short of straight above or below the subject, where its up direction is lost.")
MOST_LIGHT_FACTOR = limit("dataset_light_factor", 100.0, "", PHYSICAL, "Light and world strength vary by at most a hundredfold, about the spread between overcast shade and noon sun.")
MOST_CAMERAS = limit("dataset_cameras", 64, "cameras", PROTOCOL, "Given cameras one call cycles through.")
MOST_CLASSES = limit("dataset_classes", 4096, "classes", PROTOCOL, "Entries of a class map.")
MOST_INSTANCES = limit("dataset_instances", 65_535, "instances", MEMORY, "Labelled instances in one frame; the masks store ids as 16-bit values.")
SURFACE_POINTS = limit("dataset_surface_points", 48, "points", MEMORY, "Surface samples per instance that measure its visible fraction.")
