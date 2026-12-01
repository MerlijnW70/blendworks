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
