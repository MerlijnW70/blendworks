import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

import bpy
import numpy

from blendworks_bridge.core import Handler
from blendworks_bridge.core.limits import MAX_COVER_INSTANCES

import scene_profile

PROFILE = scene_profile.load("liquid-lake")

import lake_woodland
import to_the_horizon

OUT = PROFILE.out
BUDGET = int(os.environ.get("BLENDWORKS_COVER_BUDGET", str(PROFILE.budget(min(5_000_000, MAX_COVER_INSTANCES)))))
COVER_NEAR = 120.0
FORM = os.environ.get("BLENDWORKS_CLOUD_FORM", PROFILE.choose("sheet", "auto"))
SEED = int(os.environ.get("BLENDWORKS_TERRAIN_SEED", "3"))
LAND_RESOLUTION = int(os.environ.get("BLENDWORKS_LAND_RESOLUTION", PROFILE.choose(151, 301)))
SHOTS = os.environ.get("BLENDWORKS_SHOTS", "lake,rocks,meadow,edge").split(",")
SHADINGS = os.environ.get("BLENDWORKS_SHADINGS", "shaded").split(",")
TIME_OF_DAY = os.environ.get("BLENDWORKS_TIME", "afternoon")
TILE = 300.0
SHIFT = 4.5 * TILE
ROLLING = {"height": 9.0, "scale": 180.0, "octaves": 5, "hurst": 0.8}
HILLS = {"amplitude": 100.0, "seed": 260, "scale": 2500.0, "octaves": 3, "hurst": 0.5}
RIVER_WIDTH = 4.0
RIVER_DEPTH = 0.6
RIVER_TRIALS = int(os.environ.get("BLENDWORKS_RIVER_TRIALS", "6"))
MEADOW_NEAR = 40.0
MEADOW_FAR = 140.0
MEADOW_RADIUS = 15.0
EDGE_HEIGHT = 8.0
EDGE_RADIUS = 15.0
REEDS = [{"name": "reeds", "element": "sedge", "density": 25.0, "liquid": "shore", "shore": 1.2, "clumping": {"radius": 0.6, "per_clump": 12.0}}]
COVER = {"target": "land", "preset": "meadow", "populations": REEDS}
RINGS = ((TILE, range(3, 6), 101, 4.0), (3.0 * TILE, range(0, 3), 91, 10.0), (9.0 * TILE, range(-1, 2), 55, 40.0))
HANDLER = None
LOG = []


def cmd(name, /, **args):
    started = time.perf_counter()
    reply = HANDLER.handle({"cmd": name, "args": args})
    if not reply["ok"]:
        raise RuntimeError(f"{name}: {reply['error']['message']}")
    LOG.append({"cmd": name, "seconds": round(time.perf_counter() - started, 3)})
    print(f"ok {name} {LOG[-1]['seconds']} s", flush=True)
    return reply["result"]


def attempt(name, /, **args):
    reply = HANDLER.handle({"cmd": name, "args": args})
    LOG.append({"cmd": name, "seconds": 0.0, "ok": reply["ok"]})
    return reply["result"] if reply["ok"] else None


def tile(name, size, index, resolution, skirt, form="none"):
    """One heightfield tile of the shared noise, raised by the shared hills; both sample the same world points in every
    tile, so tiles of any size meet."""
    extra = {"skirt": True, "skirt_depth": skirt} if skirt else {}
    cmd("heightfield", name=name, size=[size, size], tile=list(index), resolution=resolution, seed=SEED, form=form, **ROLLING, **extra)
    cmd("transform", name=name, location=[index[0] * size - SHIFT, index[1] * size - SHIFT, 0.0])
    cmd("noise_displace", name=name, direction="z", **HILLS)
    cmd("assign_material", name=name, material="ground")


def terrain():
    """Rolling land around the lake in a broad valley, hills to the horizon: a 300 m tile at full detail inside three rings
    of coarser tiles out to 4 km (with the horizon option one ring, out to 450 m, and distant land beyond). Each ring's tiles are three times the size of the last, so with the shift of 1350 m every
    ring stays centred on the land; skirts close the small steps where a coarse tile meets a finer one."""
    cmd("material_procedural", name="ground", grass_ground={"density": 0.75, "dryness": 0.2})
    tile("land", TILE, (4, 4), LAND_RESOLUTION, None, form="worn")
    rings = RINGS[:1] if to_the_horizon.enabled() else RINGS
    for size, indices, resolution, skirt in rings:
        centre = (indices.start + indices.stop - 1) // 2
        for i in indices:
            for j in indices:
                if (i, j) != (centre, centre):
                    tile(f"ground_{int(size)}_{i}_{j}", size, (i, j), resolution, skirt)


def points():
    obj = bpy.data.objects["land"]
    return numpy.array([list(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def lake(heights):
    inner = heights[(numpy.abs(heights[:, 0]) < TILE * 0.3) & (numpy.abs(heights[:, 1]) < TILE * 0.3)]
    lowest = inner[numpy.argmin(inner[:, 2])]
    return cmd("liquid_body", kind="lake", name="lake", ground=["land"], point=[float(lowest[0]), float(lowest[1]), 0.0], seed=3)


def river(heights, lake_report):
    level = lake_report["level"]
    centre = numpy.array(lake_report["centre"])
    ring = heights[(heights[:, 2] > level + 2.0) & (numpy.abs(heights[:, 0]) < TILE * 0.45) & (numpy.abs(heights[:, 1]) < TILE * 0.45)]
    reach = numpy.hypot(ring[:, 0] - centre[0], ring[:, 1] - centre[1])
    ring, reach = ring[reach > 45.0], reach[reach > 45.0]
    order = numpy.argsort(-reach)
    found = []
    for index in order[: 8000: 40]:
        source = [float(ring[index][0]), float(ring[index][1]), 0.0]
        trial = attempt("liquid_body", kind="river", name="river", ground=["land"], point=source, width=RIVER_WIDTH, depth=RIVER_DEPTH, carve=False, wet_shore=False)
        if trial is None:
            continue
        cmd("delete", names=["river"])
        if trial["joins"] == "water" and trial["length"] > 80.0:
            found.append((trial["mean_speed"], source))
            if len(found) == RIVER_TRIALS:
                break
    if not found:
        raise RuntimeError("no source drains into the lake; try another BLENDWORKS_TERRAIN_SEED")
    _, source = min(found)
    return cmd("liquid_body", kind="river", name="river", ground=["land"], point=source, width=RIVER_WIDTH, depth=RIVER_DEPTH, seed=5)


def rocks():
    """Stones along the water line of the lake and the river banks, laid by `shore_stones`: in groups of alike size with bare
    shore between them, partly sunk and some standing in the shallows, angular on the bank and round where the water works
    them, granite grey with lichen on top and wet where the water reaches."""
    cmd("material_procedural", name="rock", stone={"lithology": "granite", "lichen": 0.3, "moss": 0.25})
    return cmd("shore_stones", target="land", name="shore_rocks", material="rock", shore_width=2.5, shore_depth=0.3, cluster_density=0.03, per_cluster=9.0,
               cluster_radius=0.7, size_range=[0.12, 1.4], burial=[0.2, 0.55], worked_distance=0.9, shore_wet=0.3, seed=4, max_count=700)


def ground_at(heights, x, y):
    return float(heights[numpy.argmin(numpy.hypot(heights[:, 0] - x, heights[:, 1] - y)), 2])


def rock_points(placed):
    names = placed.get("objects") or [placed["name"]]
    found = []
    for name in names:
        obj = bpy.data.objects[name]
        local = numpy.zeros(len(obj.data.vertices) * 3)
        obj.data.vertices.foreach_get("co", local)
        matrix = numpy.array(obj.matrix_world)
        found.append(local.reshape(-1, 3)[::25] @ matrix[:3, :3].T + matrix[:3, 3])
    return numpy.concatenate(found)


def main_camera(lake_report, mouth):
    """The main shot looks from a rise of the land over the lake to the river mouth, so the lake, the mouth, the rocks on
    its banks, the trees near it and the hills behind are in one frame; compose_camera stands it."""
    level = lake_report["level"]
    centre = numpy.array(lake_report["centre"])
    middle = 0.5 * (mouth[:2] + centre)
    reach = 0.5 * float(numpy.linalg.norm(mouth[:2] - centre)) + 20.0
    cmd("compose_camera", name="eye", point=[float(middle[0]), float(middle[1]), level], radius=reach, ground=["land"], must_see=["water", "horizon"],
        eye_height=[10.0, 14.0], lens=[20.0, 35.0], distance=[90.0, 200.0])
    return "eye"


def shore_camera(lake_report, placed):
    """A camera at the water line by the most crowded group of stones, stood by compose_camera once the meadow fields are
    on the land, so the cover it foresees is the cover that grows."""
    level = lake_report["level"]
    rocks = rock_points(placed)
    shore = rocks[numpy.abs(rocks[:, 2] - level) < 0.8]
    shore = shore[:: max(1, len(shore) // 1500)]
    crowded = (numpy.hypot(shore[:, None, 0] - shore[None, :, 0], shore[:, None, 1] - shore[None, :, 1]) < 2.0).sum(axis=1)
    rock = shore[numpy.argmax(crowded)]
    cmd("compose_camera", name="shore", point=[float(rock[0]), float(rock[1]), level + 0.2], radius=4.0, ground=["land"], must_see=["water"],
        anchors=placed.get("objects") or [placed["name"]], eye_height=[1.0, 1.6], lens=[20.0, 50.0], distance=[3.0, 40.0], cover=COVER, active=False)
    return "shore"


def edge_camera(eye, mouth):
    """A close view of the forest edge: the middle of its rim, from the open land before it."""
    rim = lake_woodland.rim_middle(eye, mouth)
    base = ground_at(points(), *rim)
    cmd("compose_camera", name="edge", point=[float(rim[0]), float(rim[1]), base + EDGE_HEIGHT], radius=EDGE_RADIUS, ground=["land"],
        eye_height=[1.5, 1.7], lens=[24.0, 35.0], distance=[25.0, 70.0], cover=COVER, active=False)
    return "edge"


def meadow_camera(lake_report):
    """A low camera in the meadow, at the eye height of someone sitting in the grass, looking over it to the lake."""
    level = lake_report["level"]
    centre = lake_report["centre"]
    cmd("compose_camera", name="meadow", point=[float(centre[0]), float(centre[1]), level], radius=MEADOW_RADIUS, ground=["land"], must_see=["water"],
        eye_height=[0.8, 1.1], lens=[24.0, 35.0], distance=[MEADOW_NEAR, MEADOW_FAR], cover=COVER, active=False)
    return "meadow"


def meadow_tiles():
    """The land and the ring of tiles around it share one field grid; coarser rings further out get their own."""
    tiles = [obj.name for obj in bpy.data.objects if obj.type == "MESH" and (obj.name == "land" or obj.name.startswith("ground_"))]
    inner = [name for name in tiles if name == "land" or name.startswith(f"ground_{int(TILE)}_")]
    return inner, [name for name in tiles if name not in inner]


def water_line_distances(placed):
    """How far rock vertices lie from the water: positive above the water line, negative under it."""
    from blendworks_bridge.packs.liquids import liquid_world

    water = liquid_world.Water(liquid_world.liquid_objects(bpy.context.scene))
    return -water.signed_depth(rock_points(placed), 100.0)


def build():
    cmd("new_scene")
    terrain()
    cmd("weather", preset="fair_cumulus", time_of_day=TIME_OF_DAY, form=FORM, seed=2, haze=False)
    heights = points()
    report = lake(heights)
    water = heights[numpy.abs(heights[:, 2] - report["level"]) < 0.5]
    report["centre"] = [float(numpy.median(water[:, 0])), float(numpy.median(water[:, 1]))]
    flow = river(heights, report)
    mouth = numpy.array(flow["path"][-1])
    placed = rocks()
    shots = [main_camera(report, mouth)]
    eye = numpy.array(bpy.data.objects["eye"].location)
    cmd("atmosphere")
    tiles = [obj.name for obj in bpy.data.objects if obj.type == "MESH" and (obj.name == "land" or obj.name.startswith("ground_"))]
    horizon = None
    if to_the_horizon.enabled():
        mist = {"radius": 2500.0, "fade": 6.0, "valley_width": 250.0}
        horizon = to_the_horizon.surround(cmd, tiles, "eye", water=["lake", "river"], species=("birch", "pine", "oak"), mist=mist, fields=True)
    grown = lake_woodland.grow(cmd, tiles, eye, mouth, report["centre"], "DistantForest" if horizon and "forest" in horizon else None)
    obstacles = placed.get("objects") or [placed["name"]]
    inner, outer = meadow_tiles()
    fields = cmd("meadow_fields", targets=inner, seed=5, shade=obstacles, obstacles=obstacles)
    if outer:
        cmd("meadow_fields", targets=outer, seed=5, paths="none")
    shots += [shore_camera(report, placed), edge_camera(eye, mouth), meadow_camera(report)]
    cover = cmd("ground_cover", target="land", preset="meadow", cameras=shots, near=COVER_NEAR, view_only=True, budget=BUDGET, obstacles=obstacles, seed=5, populations=REEDS)
    horizon = dict(horizon or {}, woodland=lake_woodland.summary(grown))
    cmd("save_blend", path="liquid-lake.blend")
    meadow = {"fields": {key: fields[key] for key in ("moisture", "soil", "disturbance", "shade", "grazing", "paths", "path_length")},
              "cover": {entry["name"]: entry["count"] for entry in cover["populations"]}, "structure": cover.get("structure")}
    return report, flow, placed, shots, horizon, meadow


def main():
    global HANDLER
    os.makedirs(OUT, exist_ok=True)
    HANDLER = Handler(OUT, allow_python=False, desktop=False)
    lake_report, river_report, placed, shots, horizon, meadow = build()
    distances = water_line_distances(placed)
    renders = {}
    for shot, path, key in (("eye", "lake.png", "lake"), ("shore", "rocks.png", "rocks"), ("meadow", "meadow.png", "meadow"), ("edge", "edge.png", "edge")):
        if key in SHOTS:
            for shading in SHADINGS:
                named = path if shading == "shaded" else path.replace(".png", f"-{shading}.png")
                renders[shot] = cmd("render_final", **PROFILE.shot(named, shot, shading=shading))
    final = renders.get("eye") or next(iter(renders.values()))
    summary = {
        "lake": {key: lake_report[key] for key in ("level", "area", "volume", "max_depth", "wind", "waves", "shore")},
        "river": {key: river_report[key] for key in ("length", "mean_speed", "joins", "carved_vertices")},
        "rocks": {"count": placed["count"], "objects": placed.get("objects") or [placed["name"]], "wet": placed.get("wet"),
                  "highest_above_water": round(float(distances.max()), 4), "deepest_under_water": round(float(-distances.min()), 4)},
        "cameras": shots,
        "render": {key: final[key] for key in ("samples", "time_budget", "liquids", "clouds", "atmosphere")},
        "horizon": horizon,
        "meadow": meadow,
        "commands": LOG,
    }
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=1, default=str)


if __name__ == "__main__":
    main()
