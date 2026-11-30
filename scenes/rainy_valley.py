"""Rain over a River Valley: one landscape from every nature pack at once. An eroded valley with a river, stones along its
shore and a weathered boulder at the water, an oak on the near bank, a forest whose edge faces the river from the far
bank, meadow and ground cover between them, the sky, clouds and distant land, and rain set once in the world that wets
the ground, the rocks and the plants alike. Every pack stands on the one ground and reads the one world.

Run: blender -b --factory-startup --python scenes/rainy_valley.py -- <out dir> [--profile smoke|final]"""

import os
import sys

import bpy
import numpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler, ground, world

import scene_kit
import scene_profile

PROFILE = scene_profile.load("rainy-valley")
VARIANTS = int(os.environ.get("BLENDWORKS_TREE_VARIANTS", "2"))
DETAIL = float(os.environ.get("BLENDWORKS_TREE_DETAIL", "1.0"))
SIZE = (90.0, 160.0)
TILT = 8.0
EYE = (40.0, 24.0)
RIVER = [(0.0, 38.0), (18.0, 42.0), (34.0, 37.0), (50.0, 41.0), (66.0, 46.0), (90.0, 43.0)]
FOREST = [[2.0, 60.0], [88.0, 64.0], [88.0, 86.0], [2.0, 82.0]]
COPSES = {"kind": "copses", "centre": [66.0, 26.0], "radius": 20.0, "count": 3, "copse_radius": 6.0}
WEAR = {"material": "granite", "edge": 24.0, "breaks": 2, "break_depth": 0.35, "chips": 4, "chip_depth": 0.08, "weathering": 0.12, "noise": 0.008,
        "noise_scale": 0.3}
DARKEST = 0.02
MOST_DARK = 0.03
GREY_SKY = 0.08
WEATHER = {"preset": "light_rain", "time_of_day": "morning", "wet": 0.8, "seed": 4}


def valley(cmd):
    cmd("heightfield", name="land", size=list(SIZE), resolution=PROFILE.choose(200, 480), height=5.0, scale=38.0, octaves=5, hurst=0.75, seed=21,
        attributes=["slope", "height"])
    cmd("erode", name="land", mode="thermal", iterations=PROFILE.choose(60, 200), talus_angle=30.0, seed=3)
    cmd("transform", name="land", rotation=[TILT, 0.0, 0.0])
    cmd("apply_transform", name="land", rotation=True)
    cmd("material_procedural", name="valley_ground", grass_ground={"density": 0.8, "dryness": 0.2})
    cmd("assign_material", name="land", material="valley_ground")
    return cmd("liquid_body", kind="river", name="river", ground=["land"], path=[[x, y, 0.0] for x, y in RIVER], width=6.0, depth=0.8,
               wind={"speed": 2.0, "direction": 200.0}, seed=5)


def rocks(cmd, h):
    cmd("material_procedural", name="granite", stone={"lithology": "granite", "lichen": 0.3, "moss": 0.4})
    stones = cmd("shore_stones", target="land", name="shore_rocks", material="granite", shore_width=1.6, shore_depth=0.4, cluster_density=0.12,
                 per_cluster=10.0, cluster_radius=0.8, size_range=[0.08, 0.7], worked_distance=1.2, classes=PROFILE.choose(2, 4), variants=PROFILE.choose(1, 2), seed=4,
                 max_count=PROFILE.choose(150, 900))
    w = scene_kit.points("river")
    near = w[(w[:, 0] > 40.0) & (w[:, 0] < 46.0)]
    x, y = float(near[:, 0].mean()), float(near[:, 1].min()) - 1.4
    scene_kit.stone(cmd, "boulder", [1.6, 1.3, 1.0], [x, y], scene_kit.ground_at(h, x, y), 41, 25.0, WEAR, sink=0.25)
    return (stones.get("objects") or [stones["name"]]) + ["boulder"]


def oak(cmd, h):
    x, y = 22.0, 36.0
    cmd("material_procedural", name="oak_bark", bark={"grain": "y", "coordinates": "uv"})
    cmd("material_procedural", name="oak_leaf", leaf={"cutout": True, "leaf_type": "broadleaf"})
    cmd("grow_tree", name="oak", preset="oak", seed=7, location=[x, y, scene_kit.ground_at(h, x, y) - 0.05], height=11.0, limit=0)
    cmd("tree_mesh", name="oak", bark_material="oak_bark", wood_material="oak_bark", root_material="oak_bark")
    cmd("tree_leaves", name="oak_bark", leaves_name="oak_leaves", material="oak_leaf", species="oak", seed=7, **({"detail": "low"} if DETAIL < 1.0 else {}))
    return "oak_bark"


def forest(cmd):
    return cmd("woodland", name="Woodland", ground=["land"], stands=[{"kind": "forest", "outline": FOREST}, COPSES], species=["oak", "maple", "willow"], rim_wander=8.0, variants=VARIANTS, points_share=min(1.0, DETAIL),
               detail="full" if DETAIL >= 1.0 else "low", understorey=DETAIL >= 1.0, parallel=False, seed=9)


def wetted_by_kind(report):
    wet = set(report["wet"]["materials"])
    kinds = {"ground": {"valley_ground"}, "rocks": {"granite"}, "trees": {"oak_bark", "oak_leaf"}}
    kinds["cover"] = {slot.material.name for obj in bpy.data.objects if obj.name.startswith("GroundCover") for slot in obj.material_slots if slot.material}
    return {kind: sorted(names & wet) for kind, names in kinds.items()}


def one_world_and_ground(report):
    scene = bpy.context.scene
    state = world.read(scene.world)
    if state.sky is None or state.air is None or len(bpy.data.worlds) != 1:
        raise RuntimeError(f"the scene needs one world with sky and air, found {len(bpy.data.worlds)} worlds")
    missing = sorted(set(ground.FIELDS) - set(ground.PROVIDERS))
    if missing:
        raise RuntimeError(f"no pack provides the ground fields {missing}")
    dry = [kind for kind, names in wetted_by_kind(report).items() if not names]
    if dry:
        raise RuntimeError(f"the rain set in the world wets nothing of {dry}")
    return {"world": scene.world.name, "fields": sorted(ground.PROVIDERS)}


def rendered_like_rain(path):
    image = bpy.data.images.load(path)
    width, height = image.size
    rgb = numpy.empty(width * height * 4, dtype=numpy.float32)
    image.pixels.foreach_get(rgb)
    bpy.data.images.remove(image)
    rgb = rgb.reshape(height, width, 4)[::-1, :, :3]
    dark = float((rgb @ numpy.array([0.2126, 0.7152, 0.0722]) < DARKEST).mean())
    sky = rgb[: max(1, height // 8)].reshape(-1, 3).mean(axis=0)
    if dark > MOST_DARK or sky.max() - sky.min() > GREY_SKY:
        raise RuntimeError(f"the rain renders {dark:.1%} near-black pixels and a sky of {numpy.round(sky, 3).tolist()}, not a grey overcast")


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    cmd("new_scene")
    valley(cmd)
    h = scene_kit.points("land")
    obstacles = rocks(cmd, h) + [oak(cmd, h)]
    forest(cmd)
    cmd("meadow_fields", targets=["land"], seed=5, shade=obstacles, obstacles=obstacles)
    w = scene_kit.points("river")
    reach = w[(w[:, 0] > 40.0) & (w[:, 0] < 48.0)]
    target = [44.0, float(numpy.median(reach[:, 1])) + 20.0, float(reach[:, 2].max()) + 4.0]
    cmd("add_camera", name="eye", location=[EYE[0], EYE[1], scene_kit.ground_at(h, *EYE) + 9.0], target=target, lens=24.0)
    cmd("ground_cover", target="land", preset="meadow", camera="eye", near=10.0, view_only=True, budget=PROFILE.budget(1_000_000), obstacles=obstacles,
        trees=["oak_bark"], seed=6)
    cmd("distant_land", terrain=["land"], style="rolling", seed=21)
    report = cmd("weather", **WEATHER)
    one_world_and_ground(report)
    cmd("save_blend", path="rainy-valley.blend")
    cmd("render_final", **PROFILE.shot("rainy-valley.png", "eye"))
    rendered_like_rain(os.path.join(PROFILE.out, "rainy-valley.png"))


main()
