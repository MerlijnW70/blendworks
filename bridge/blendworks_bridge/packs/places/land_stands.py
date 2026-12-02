"""The landscape's woodland, laid out from the view: a forest whose rim faces the water across from the eye, copses on the dry land, a hedgerow along a field edge."""

import numpy

from . import land_rules
from .land_terrain import scene_tiles
from .land_water import mouth

WOODLAND = "Woodland"


def anchor(site):
    end = mouth(site)
    if end is not None:
        return end[:2]
    if site.water is not None:
        return numpy.asarray(site.water["centre"], dtype=float)
    return numpy.zeros(2)


def eye_of(site):
    found = getattr(site, "eye", None)
    return numpy.array([0.0, -0.5 * site.extent]) if found is None else numpy.asarray(found[:2], dtype=float)


def frame(site):
    eye = eye_of(site)
    ahead = anchor(site) - eye
    if numpy.linalg.norm(ahead) < 1e-6:
        ahead = numpy.array([0.0, 1.0])
    ahead = ahead / numpy.linalg.norm(ahead)
    return ahead, numpy.array([-ahead[1], ahead[0]])


def enclosing(site):
    radius = 0.5 * site.extent - land_rules.stands(site.rule)["forest"]["rim"]
    return {"kind": "grove", "centre": [0.0, 0.0], "radius": radius}


def forest_outline(site):
    rule = land_rules.stands(site.rule)["forest"]
    ahead, side = frame(site)
    rim = anchor(site) + ahead * rule["rim"]
    far = rim + ahead * rule["depth"]
    near_corner, far_corner = rim - side * rule["half"], rim + side * rule["half"] + ahead * rule["slant"]
    return [[float(x), float(y)] for x, y in (near_corner, far_corner, far + side * rule["half"], far - side * rule["half"])]


def copses(site):
    rule = land_rules.stands(site.rule)["copses"]
    centre = anchor(site) if site.water is None else numpy.asarray(site.water["centre"], dtype=float)
    return {"kind": "copses", "centre": [float(centre[0]), float(centre[1])], "radius": rule["area"], "count": rule["count"], "copse_radius": rule["radius"]}


def hedgerow(site):
    rule = land_rules.stands(site.rule)["hedgerow"]
    ahead, side = frame(site)
    start = eye_of(site) + side * rule["side"]
    line = [start] + [start + ahead * share * rule["length"] + side * bend for share, bend in rule["bends"]]
    return {"kind": "hedgerow", "line": [[float(x), float(y)] for x, y in line]}


def stands(site):
    found = []
    for item in site.has("trees", command="woodland"):
        stand = item["args"].get("stand")
        if stand == "forest" and not any(entry["kind"] == "forest" for entry in found):
            found.append(enclosing(site) if site.rule["forest"] == "around" else {"kind": "forest", "outline": forest_outline(site)})
        elif stand == "copses" and not any(entry["kind"] == "copses" for entry in found):
            found.append(copses(site))
        elif stand == "hedgerow" and not any(entry["kind"] == "hedgerow" for entry in found):
            found.append(hedgerow(site))
    return found


def grow(site):
    found = stands(site)
    if not found:
        return None
    site.call.working_on("woodland")
    rules = land_rules.stands(site.rule)
    quality = site.quality
    site.forest = next((entry["outline"] for entry in found if entry["kind"] == "forest"), None)
    return site.call("woodland", name=WOODLAND, ground=scene_tiles(site), stands=found, species=list(site.plan["species"]["near"]),
                     variants=quality["tree_variants"], points_share=min(1.0, quality["tree_detail"]), detail="full" if quality["tree_detail"] >= 1.0 else "low",
                     rim_wander=rules["rim_wander"], rim_wavelength=rules["rim_wavelength"], parallel=quality["parallel"], seed=site.seed("woodland"))


def rim_middle(site):
    outline = getattr(site, "forest", None)
    if outline is None or site.rule["forest"] == "around":
        return None
    return 0.5 * (numpy.asarray(outline[0]) + numpy.asarray(outline[1]))


def summary(result):
    keep = ("plants", "classes", "class_shares", "regularity", "clustering", "species", "budget")
    report = {key: result[key] for key in keep}
    report["layers"] = {key: value["count"] for key, value in result["layers"].items()}
    report["stands"] = [{key: stand[key] for key in ("kind", "area", "counts")} for stand in result["stands"]]
    report["canopy"] = {name: entry["covered_share"] for name, entry in result["canopy"]["ground"].items() if entry["covered_share"] > 0.0}
    return report
