"""Builds a landscape place: ground, weather, water, stones, the wide view, horizon, woodland, fields, the detail views and the cover, in dependency order."""

from . import place_rules, land_life, land_rules, land_stands, land_views, land_water, place_sky
from .land_terrain import LAND, Site, build as build_ground
from .place_stages import Stage, run
from ...core.errors import BridgeError

STONE_MATERIAL = "rock"


def world(site):
    site.call.working_on("world")
    site.call("new_scene")
    site.call("phenology", **site.plan["phenology"])


def weather(site):
    return place_sky.weather(site, site.quality["cloud_form"])


def water(site):
    found = [item for item in site.has("water") if item["args"]["kind"] in land_rules.WATER]
    own = site.rule["water"]
    if own in land_rules.WATER and not any(item["args"]["kind"] == own for item in found):
        found.insert(0, {"element": own, "args": {"kind": own}})
    if not found:
        return None
    site.call.working_on(found[0].get("what", found[0]["element"]))
    report = land_water.standing(site, found[0])
    if report is None:
        return {"built": False, "reason": f"no hollow near the middle holds a {found[0]['args']['kind']} of {land_rules.WATER[found[0]['args']['kind']]['least_area']} m2"}
    return {key: report[key] for key in ("level", "area", "volume", "max_depth", "wind", "waves", "shore")}


def river(site):
    wanted = [item for item in site.has("water") if item["args"]["kind"] == "river"]
    if not wanted:
        return None
    site.call.working_on(wanted[0]["what"])
    report = land_water.river(site, wanted[0])
    return None if report is None else {key: report[key] for key in ("length", "mean_speed", "joins", "carved_vertices")}


def stones(site):
    wanted = site.has("rocks", command="shore_stones")
    if not wanted or site.water is None:
        return None
    site.call.working_on(wanted[0]["what"])
    stones_rule = land_rules.stones_for(site.rule)
    site.call("material_procedural", name=STONE_MATERIAL, **stones_rule["material"])
    placed = site.call("shore_stones", target=LAND, name="shore_rocks", material=STONE_MATERIAL, seed=site.seed("rocks"), **stones_rule["shore"])
    site.stones = placed.get("objects") or [placed["name"]]
    return {"count": placed["count"], "objects": list(site.stones), "wet": placed.get("wet"), **land_water.water_line(site.stones)}


def view(site):
    site.call.working_on("camera")
    site.shots.append({"view": "wide", "camera": land_views.wide(site)})
    site.eye = land_views.eye_location()


def air(site):
    site.call.working_on("air")
    site.call("atmosphere")


def horizon(site):
    return land_life.horizon(site)


def trees(site):
    grown = land_stands.grow(site)
    return None if grown is None else land_stands.summary(grown)


def reframe(site):
    site.call.working_on("camera")
    made = land_views.reframe(site)
    if made is not None:
        site.eye = land_views.eye_location()
    return made


def fields(site):
    return land_life.fields(site)


def cameras(site):
    site.call.working_on("camera")
    missing = {}
    for name in site.plan["camera"]["views"]:
        if name not in land_views.DETAIL:
            continue
        try:
            made = land_views.DETAIL[name](site)
        except BridgeError as error:
            missing[name] = error.message
            continue
        if made is not None:
            site.shots.append({"view": name, "camera": made})
    return {"cameras": [shot["camera"] for shot in site.shots], "not_stood": missing}


def cover(site):
    return land_life.cover(site, [shot["camera"] for shot in site.shots])


STAGES = (
    Stage("world", (), world, "an empty scene in metres"),
    Stage("ground", ("world",), build_ground, "every part stands on the one ground"),
    Stage("weather", ("ground",), weather, "the weather's wind raises the waves of the water"),
    Stage("water", ("weather",), water, "the water lies in the lowest ground"),
    Stage("river", ("water",), river, "a river drains into the standing water"),
    Stage("stones", ("river",), stones, "stones lie along the water line of every body"),
    Stage("view", ("stones",), view, "the wide view frames the water with the stones in the foreground"),
    Stage("air", ("view",), air, "the air between the eye and the land"),
    Stage("horizon", ("air",), horizon, "distant land is built for the view"),
    Stage("trees", ("view", "river"), trees, "the forest rim faces the water across from the eye"),
    Stage("reframe", ("trees",), reframe, "a view that the trees grew over is stood again among them"),
    Stage("fields", ("reframe", "stones"), fields, "the meadow fields read the canopy shade and the stones"),
    Stage("cameras", ("fields",), cameras, "detail views foresee the cover the fields grow"),
    Stage("cover", ("cameras",), cover, "cover grows where the cameras see it"),
    Stage("wet", ("cover",), place_sky.wet_everything, "rain wets every material once all are made"),
    Stage("exposure", ("wet",), place_sky.twilight, "after sunset the cameras keep the low light of dusk"),
)


INSIDE_WOOD = tuple(
    Stage(stage.name, {"trees": ("river", "stones"), "view": ("trees",)}.get(stage.name, stage.needs), stage.run,
          {"trees": "inside a wood the trees stand first", "view": "the eye is stood among the trees, with a clear sight between the trunks"}.get(stage.name, stage.reason))
    for stage in STAGES
)


def stages(plan):
    return INSIDE_WOOD if place_rules.LANDSCAPE_RULES[plan["place"]]["forest"] == "around" else STAGES


def build(calls, plan):
    site = Site(calls, plan)
    site.cover_populations = land_life.populations(site)
    site.cover_wish = lambda: land_life.wish(site)
    report = run(stages(plan), site)
    return site, report
