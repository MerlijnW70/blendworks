"""The landscape's horizon, meadow fields and ground cover: distant land with its fields, forest and mist, then the fields and the cover the cameras see."""

from . import land_rules
from .land_terrain import LAND, scene_tiles
from .land_water import bodies
from ...core.limits import MAX_COVER_INSTANCES

DISTANT = "DistantLand"


def horizon(site):
    if not site.has("horizon", command="distant_land") and not site.has("horizon", command="distant_forest"):
        return None
    site.call.working_on("distant land")
    tiles = scene_tiles(site)
    covered = [name for name in tiles if name != LAND]
    quality = site.quality
    seed = site.seed("horizon")
    land = site.call("distant_land", terrain=list(tiles), style=land_rules.HORIZON["style"], camera="eye", detail=quality["far_detail"], seed=seed)
    report = {"land": {key: land[key] for key in ("triangles", "rings", "border", "statistics", "curvature")}}
    made = site.call("meadow_fields", targets=[land["name"]], seed=seed, paths="none")
    report["fields"] = {key: made[key] for key in ("grid", "moisture", "grazing")}
    made = site.call("land_cover", targets=covered + [land["name"]], ground=list(tiles) + [land["name"]], camera="eye", seed=seed)
    report["land_cover"] = {name: entry["shares"] for name, entry in made["targets"].items()}
    if site.has("horizon", command="distant_forest"):
        site.call.working_on(site.has("horizon", command="distant_forest")[0]["what"])
        grown = site.call("distant_forest", land=land["name"], camera="eye", species=list(site.plan["species"]["far"]), tree_detail=quality["far_tree_detail"],
                          frames=quality["far_frames"], seed=seed, view_only=False, **({"ground": covered} if covered else {}))
        report["forest"] = {key: grown[key] for key in ("counts", "cover", "switches", "calibration")}
    if site.has("mist"):
        site.call.working_on(site.has("mist")[0]["what"])
        made = site.call("valley_mist", ground=list(tiles) + [land["name"]] + bodies(site), **mist_rule(site))
        report["mist"] = {key: made.get(key) for key in ("coverage", "low_ground", "extinction_per_metre", "formed")}
    site.call.working_on("air")
    made = site.call("atmosphere", **land_rules.HORIZON["haze"])
    report["haze"] = {"visibility": made["visibility"], "method": made["method"]}
    return report


def mist_rule(site):
    return land_rules.mist(site.rule)


def fields(site):
    site.call.working_on("meadow fields")
    obstacles = list(site.stones)
    extra = {"shade": obstacles, "obstacles": obstacles} if obstacles else {}
    made = site.call("meadow_fields", targets=scene_tiles(site), seed=site.seed("fields"), **extra)
    return {key: made[key] for key in ("moisture", "soil", "disturbance", "shade", "grazing", "paths", "path_length")}


def population(item):
    kind = item["args"]["element"]
    made = {"name": item["noun"].replace(" ", "_")[:40] or kind, "element": kind, **land_rules.POPULATIONS[kind]}
    if land_rules.by_water(item):
        made["liquid"] = "shore"
    else:
        made.pop("shore", None)
    return made


def populations(site):
    chosen = preset(site)
    return [population(item) for item in site.has("cover", command="ground_cover") if "element" in item["args"] and chosen not in item.get("grown_by", {})]


def preset(site):
    named = [item["args"]["preset"] for item in site.has("cover", command="ground_cover") if "preset" in item["args"]]
    return named[0] if named else site.plan["cover"]


def wish(site):
    found = {"target": LAND, "preset": preset(site)}
    if site.cover_populations:
        found["populations"] = list(site.cover_populations)
    return found


def cover(site, cameras):
    site.call.working_on("ground cover")
    rule = land_rules.cover(site.rule)
    budget = max(rule["least"], int(min(rule["most"], MAX_COVER_INSTANCES) * site.quality["cover_share"]))
    obstacles = {"obstacles": list(site.stones)} if site.stones else {}
    extra = {"populations": list(site.cover_populations)} if site.cover_populations else {}
    made = site.call("ground_cover", target=LAND, preset=preset(site), cameras=cameras, near=rule["near"], view_only=True, budget=budget,
                     seed=site.seed("cover"), **obstacles, **extra)
    return {"cover": {entry["name"]: entry["count"] for entry in made["populations"]}, "structure": made.get("structure"),
            "season": {entry["name"]: entry["season"] for entry in made["populations"] if "season" in entry}}
