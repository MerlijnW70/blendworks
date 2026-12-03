from ...core.limit_base import MEMORY, PHYSICAL, TIME, limit
from ...core.limits import MAX_SCENE_MEMORY

BYTES_PER_TRIANGLE = limit("render_bytes_per_triangle", 95, "bytes", MEMORY,
                           "Cycles memory per rendered triangle, measured in Blender 5.2: 173 MiB more peak render memory for a grid of 1 996 002 triangles.")
BYTES_PER_INSTANCE = limit("render_bytes_per_instance", 587, "bytes", MEMORY,
                           "Cycles memory per object instance, measured in Blender 5.2: 112 MiB more peak render memory for 200 000 instances of a cube.")
RENDER_TRIANGLES = limit("render_triangles", MAX_SCENE_MEMORY.plain() // BYTES_PER_TRIANGLE.plain(), "triangles", MEMORY,
                         "scene_memory divided by the measured render memory per triangle.")
RENDER_MEMORY = limit("render_memory", MAX_SCENE_MEMORY.plain(), "bytes", MEMORY,
                      "The scene memory share: the estimated geometry, instance and image memory of one render.")
SHADER_NODES = limit("shader_nodes", 800, "nodes", TIME,
                     "Nodes in one material, groups counted through: twice the largest material of the showcase scenes, measured (390 nodes, a painted wall).")
DISPLACEMENT_SHARE = limit("displacement_share", 0.25, "", PHYSICAL,
                           "True displacement may move a surface at most this share of its object's largest size; more folds it through itself.")
STUDIO_LOWEST_VIEW = limit("studio_lowest_view", 10.0, "deg", PHYSICAL, "A studio camera looks up at most 10 degrees from below the object's centre; lower it sees under the sweep's floor.")
STUDIO_HIGHEST_VIEW = limit("studio_highest_view", 80.0, "deg", PHYSICAL, "A studio camera looks down at most 80 degrees; straight down the sweep's curve leaves the frame.")
STUDIO_WIDEST_LENS = limit("studio_widest_lens", 24.0, "mm", PHYSICAL, "Below 24 mm on full frame a product shot bulges at the near corners.")
STUDIO_LEAST_FILL = limit("studio_least_fill", 0.3, "", PHYSICAL, "An object filling under 30 % of the frame is lost on the paper.")
STUDIO_MOST_FILL = limit("studio_most_fill", 0.98, "", PHYSICAL, "An object filling more than 98 % of the frame touches its edges.")
STUDIO_MOST_RATIO = limit("studio_most_ratio", 16.0, "", PHYSICAL, "Key-to-fill ratios run from 1:1 (flat) to 16:1 (four stops, near black shadows).")
STUDIO_MOST_RIM = limit("studio_most_rim", 4.0, "", PHYSICAL, "A rim light four times the key burns the edges out.")
STUDIO_LEAST_RATIO = limit("studio_least_ratio", 1.0, "", PHYSICAL, "A fill brighter than the key turns it into the key.")
