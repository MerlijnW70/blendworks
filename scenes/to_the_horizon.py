"""The "to the horizon" option of the example scenes: distant land around the scene's terrain, forest on it, mist in the
low ground and haze over everything. Each example calls surround() after it has built its own land and cameras; with
the option off it is never called and the scene renders as before."""
import os

OPTION = os.environ.get("BLENDWORKS_HORIZON", "")
FOREST_DETAIL = float(os.environ.get("BLENDWORKS_HORIZON_TREES", "0.3"))
LAND_DETAIL = int(os.environ.get("BLENDWORKS_HORIZON_DETAIL", "128"))
FRAMES = int(os.environ.get("BLENDWORKS_HORIZON_FRAMES", "8"))


def enabled():
    return OPTION in ("rolling", "ranges")


def surround(cmd, terrain, camera, water=(), species=("pine", "oak", "birch"), visibility=None, mist=None, forest=True, seed=0, haze=True, fields=False, covered=()):
    land = cmd("distant_land", terrain=list(terrain), style=OPTION or "rolling", camera=camera, detail=LAND_DETAIL, seed=seed)
    report = {"land": {key: land[key] for key in ("triangles", "rings", "border", "statistics", "curvature")}}
    if fields:
        made = cmd("meadow_fields", targets=[land["name"]], seed=seed, paths="none")
        report["fields"] = {key: made[key] for key in ("grid", "moisture", "grazing")}
    ground = list(terrain) + [land["name"]]
    made = cmd("land_cover", targets=list(covered) + [land["name"]], ground=ground, camera=camera, seed=seed)
    report["land_cover"] = {name: entry["shares"] for name, entry in made["targets"].items()}
    if forest:
        grown = cmd("distant_forest", land=land["name"], camera=camera, species=list(species), tree_detail=FOREST_DETAIL,
                    frames=FRAMES, seed=seed, view_only=False, **({"ground": list(covered)} if covered else {}))
        report["forest"] = {key: grown[key] for key in ("counts", "cover", "switches", "calibration")}
    if mist is not None:
        made = cmd("valley_mist", ground=list(terrain) + [land["name"]] + list(water), **mist)
        report["mist"] = {key: made.get(key) for key in ("coverage", "low_ground", "extinction_per_metre", "formed")}
    if haze:
        made = cmd("atmosphere", height_falloff=1200.0, method="depth", **({} if visibility is None else {"visibility": visibility}))
        report["haze"] = {"visibility": made["visibility"], "method": made["method"]}
    return report


def living_land(cmd, terrain, land, camera, species=("oak", "birch", "pine"), seed=0, view_only=True):
    ground = list(terrain) + [land]
    made = cmd("land_cover", targets=[land], ground=ground, camera=camera, seed=seed)
    grown = cmd("distant_forest", land=land, camera=camera, species=list(species), tree_detail=FOREST_DETAIL, frames=FRAMES, seed=seed, view_only=view_only)
    return {"land_cover": made["targets"][land]["shares"], "forest": {key: grown[key] for key in ("counts", "cover", "switches")}}
