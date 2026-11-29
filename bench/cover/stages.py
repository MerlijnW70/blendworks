"""Per-stage seconds of ground_cover and meadow_fields from the runs of bench/cover/profile_scene.py: the cumulative
cProfile time of the function that makes each stage, and the wall time of both commands.

Run: python bench/cover/stages.py <folder of runs>"""
import glob
import json
import os
import pstats
import sys

STAGES = (
    ("drawing factor", "cover_plan.py", "drawing_factor"),
    ("uniform candidates", "cover_sampling.py", "uniform_candidates"),
    ("clumped candidates", "cover_sampling.py", "clumped_candidates"),
    ("field masks", "cover_masks.py", "population_masks"),
    ("distance and noise masks", "cover_masks.py", "expensive_masks"),
    ("obstacle build", "cover_masks.py", "obstacle_set"),
    ("view distances", "cover_sampling.py", "distances"),
    ("placement", "cover_plan.py", "place_population"),
    ("rim lift", "cover_plan.py", "rim_lift"),
    ("stone lean", "cover_plan.py", "lean_on_stones"),
    ("elements", "ground_cover.py", "build_elements"),
    ("edge fade", "ground_cover.py", "edge_fade"),
    ("far layer", "ground_cover.py", "far_layer"),
    ("read surface", "scatter_surface.py", "read_surface"),
    ("surface tree", "cover_sampling.py", "surface_tree"),
    ("shore depth", "liquid_masks.py", "corner_depth"),
    ("structure", "cover_structure.py", "__init__"),
    ("point objects", "cover_nodes.py", "points_object"),
    ("contact write", "cover_contact.py", "write_contact"),
)
SMALLEST = 0.05


def cumulative(stats, file, function):
    return max((entry[3] for (path, _, name), entry in stats.stats.items() if path.endswith(file) and name == function), default=0.0)


def summary(folder):
    found = glob.glob(os.path.join(folder, "*.json"))
    if not found:
        return None
    with open(found[0], encoding="utf-8") as handle:
        run = json.load(handle)
    row = {"run": os.path.basename(folder), "total": round(run["total"], 1)}
    for command in ("ground_cover", "meadow_fields"):
        walls = [wall for name, wall, _ in run["commands"] if name == command]
        if walls:
            row[command] = round(sum(walls), 2)
    stages = {}
    for path in glob.glob(os.path.join(folder, "*-ground_cover.prof")):
        stats = pstats.Stats(path)
        for label, file, function in STAGES:
            seconds = cumulative(stats, file, function)
            if seconds > SMALLEST:
                stages[label] = round(seconds, 2)
    row["stages"] = stages
    return row


def main():
    rows = [summary(folder) for folder in sorted(glob.glob(os.path.join(sys.argv[1], "*")))]
    print(json.dumps([row for row in rows if row], indent=1))


main()
