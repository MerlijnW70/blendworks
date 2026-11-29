# Ground cover speed

`ground_cover` and `meadow_fields` run their hot loops in the native core (`native/`, see `terrain-core.md`), and their results stay equal to the bit to what the Python code gave before. Each kernel has a Python reference that uses the same operations in the same order (or, where it reproduces a Blender call, the Blender call itself), and without the core the bridge runs the reference. The entry points are in `bridge/blendworks_bridge/cover_kernels.py`; each takes `engine="auto"` (the core when it is loaded, else the reference), `"core"` or `"python"`, and `threads` (default: the CPU count, at most 4). Every kernel splits its points over the threads in fixed blocks, and each output value depends only on its own point, so the thread count never changes a result.

| Kernel | Export | Reference | What it reproduces |
|---|---|---|---|
| View distances | `bw_view_distances` | `view_distances_reference` | the smallest numpy norm from each point to the camera origins (sums left to right, as numpy reduces three values) |
| Triangle view gaps | `bw_triangle_gaps` | `triangle_gaps_reference` | the distance from each triangle's centre to the nearest camera less its largest corner distance |
| Box gaps | `bw_box_gaps` | `box_gaps_reference` | each point's distance to the nearest obstacle box, and whether a box encloses it |
| Nearest path or shore sample | `bw_nearest_distances` | `nearest_distances_reference` | `mathutils.kdtree.KDTree.find` on points at z 0: single-precision coordinates, `(dx² + dy²) + dz²` in single precision, its square root |
| Nearest triangle | `bw_triangle_tree`, `bw_tree_distances`, `bw_triangle_distances` | `triangle_distances_reference` | the distance `BVHTree.find_nearest` returns: Blender's `closest_on_tri_to_point_v3` operation for operation, the squared distance and its root in single precision |
| Ray hits | `bw_tree_rays` | `ray_hits_reference` | the hit point `BVHTree.ray_cast` returns: the direction normalised as `normalize_v3` does, Blender's leaf box test (the triangle's box grown by `FLT_EPSILON`, Fyffe's slab test) and `isect_ray_tri_watertight_v3`, the nearest hit below the length |
| Surface crossings | `bw_tree_crossings` | `crossings_reference` | the inside test of obstacles: rays upward, each next ray starting a step past the last hit in single precision as mathutils vectors add |
| Walking times | `bw_walk_times` | `walk_times_reference` | Dijkstra over the meadow path grid with Tobler's hiking function, ties broken by time, then row, then column, as the heap of tuples breaks them |

## Why the tree kernels match Blender

The smallest distance from a point to a mesh, and the nearest ray hit, do not depend on how the triangles are searched: every triangle that could be nearest is tested with Blender's own arithmetic, and the smallest value wins, whatever the order. The kernels' own trees skip a node only when its box lies farther than the best value found, with a margin of 1e-4 of the distance plus 1e-5 per metre of coordinate, far above single-precision rounding. The point a ray hits is the origin plus the direction times that smallest distance, so it does not depend on the order either.

What does depend on the search order is which triangle wins a tie: the face index and the location `find_nearest` returns when the nearest point lies on an edge shared by two triangles. Those calls (the clumped candidates' surface points and the lean of grass on stones) stay on Blender's `BVHTree`; only their batching changed.

## Exact Python changes

- The view gaps of the surface triangles are computed once per surface and view instead of once per population.
- The obstacle mesh is read with `foreach_get` and transformed exactly as `matrix @ vertex.co` does in mathutils (products in single precision, the row summed in double precision and rounded to single).
- The surface's Blender tree is built from each vertex once; the triangles, their order and their coordinates are those of the corners.
- Open edges are found with one integer key per edge instead of rows of pairs.

## Tests

- `bridge/tests/test_cover_kernels.py`: each kernel equals its reference to the bit on fixed seeds, at 1 and 4 threads, including rays through grid vertices and edges, limited and unlimited rays, and points on and just below closed surfaces.
- `bridge/tests/test_cover_record.py`: a meadow with stones, a boulder, two cameras and fields, whose cover instances, their attributes and the fields equal a recorded set: per array the sha256 of its little-endian bytes after a fixed sort by position, its count and summary statistics, in `bridge/tests/fixtures/cover_record.json`. `npx tsx bench/cover/record.ts` regenerates the set from main in a temporary worktree.
- `bridge/tests/test_cover_speed.py`: each kernel's time over its reference's time on a fixed workload, both measured back to back, must stay below 1 and within 4 times the ratio in `bench/cover/speed-calibration.json` (record it with `blender -b --factory-startup --python bench/cover/calibrate.py`).
- The Rust tests check the trees against brute force over all triangles.

## Measuring

`npx tsx bench/cover/run.ts` runs the four showcase scenes with a cProfile of every `ground_cover` and `meadow_fields` call; `python bench/cover/stages.py <out>` prints the per-stage table. Full scene runs on a busy host vary by tens of seconds, so the table below comes from replays: `bench/cover/capture.py` saves the scene before every watched call of a scene run, and `bench/cover/replay.py` runs each saved call on its saved scene with a given checkout, the fastest of several runs, and records a digest of every object, world matrix and mesh attribute the call left. The two checkouts were replayed alternately on the same saved scenes, and their digests were equal for every call.

## Results

Seconds per command on the saved scenes of the four showcase scenes, before (main at 933709a) and after, each the fastest of at least two alternating runs at 4 threads on a shared 32-thread Windows host under load from other jobs. The scene digests of both checkouts were equal for every call.

| Scene | Profile | Command | Before | After | Speedup |
|---|---|---|---|---|---|
| dawn_pond | final | ground_cover | 26.7 | 14.8 | 1.80x |
| dawn_pond | final | meadow_fields | 4.0 | 3.0 | 1.33x |
| golden_hour_oak | final | ground_cover | 26.8 | 14.8 | 1.81x |
| golden_hour_oak | final | meadow_fields | 3.2 | 2.2 | 1.44x |
| liquid_lake | final | ground_cover | 84.4 | 31.7 | 2.66x |
| liquid_lake | final | meadow_fields, first call | 6.3 | 3.9 | 1.62x |
| river_closeup | final | ground_cover | 16.9 | 15.5 | 1.09x |
| dawn_pond | smoke | ground_cover | 45.0 | 10.7 | 4.21x |
| golden_hour_oak | smoke | ground_cover | 50.1 | 8.8 | 5.72x |
| liquid_lake | smoke | ground_cover | 19.7 | 9.1 | 2.17x |
| river_closeup | smoke | ground_cover | 16.8 | 16.1 | 1.04x |

Stages of ground_cover at the final profile, from one profiled run each (cumulative seconds; profiling adds overhead):

| Stage | dawn_pond | golden_hour_oak | liquid_lake | river_closeup |
|---|---|---|---|---|
| drawing factor (view gaps) | 2.7 → 0.1 | 2.4 → 0.1 | 34.8 → 0.6 | 1.6 → 0.0 |
| distance and noise masks | 6.0 → 2.3 | 1.8 → 0.8 | 19.2 → 3.7 | 4.6 → 2.1 |
| obstacle build | 5.4 → 1.1 | 1.7 → 0.5 | 4.2 → 0.8 | 4.2 → 0.8 |
| view distances | 0.6 → 0.0 | 1.0 → 0.0 | 12.2 → 0.1 | 0.3 → 0.0 |
| placement | 2.5 → 1.5 | 3.4 → 1.9 | 12.6 → 4.8 | 0.8 → 1.6 |
| rim lift | 1.7 → 0.7 | 2.7 → 1.0 | 9.6 → 1.8 | — |
| edge fade | 3.6 → 0.7 | 2.6 → 0.8 | 0.5 → 0.1 | 1.8 → 0.4 |
| surface tree | 1.4 → 0.4 | 1.1 → 0.5 | 0.4 → 0.1 | 0.9 → 0.3 |
| clumped candidates | 2.7 → 2.0 | 2.8 → 2.5 | 9.3 → 10.4 | 1.2 → 0.5 |
| elements | 3.8 → 3.8 | 3.4 → 3.9 | 4.0 → 4.1 | 3.8 → 3.8 |
| far layer | 1.7 → 1.8 | 1.8 → 1.7 | 1.3 → 1.2 | 1.5 → 1.4 |
| meadow fields inside cover (structure) | — | — | — | 6.3 → 4.3 |
| whole command, profiled | 26.8 → 16.7 | 23.4 → 16.1 | 92.2 → 35.3 | 23.5 → 16.9 |

What remains is mostly outside the kernels: building the element materials, the far layer's probe render, Blender's `find_nearest` for clumped candidates (kept for its tie-breaking) and, at the river, the sediment and wetness fields computed for the cover. That is why river_closeup gains little. The second `meadow_fields` call of liquid_lake (about 1.1 s) measured equal in both profiles; its timed runs differ by up to 0.3 s between rounds.
