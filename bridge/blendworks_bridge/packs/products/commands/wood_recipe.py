import json
import os

import bpy

from ....core.errors import BridgeError, bad_args
from ....core.limits import MAX_CURVE_POINTS, MAX_SEED
from ....core.registry import COMMANDS, command
from ....core.schema import CREATES, array, described, integer, number, obj, point2, ref, string
from ....core.util import require_free_name
from ..prop_build import run
from ..limits_props import PROP_DIMENSION
from ..limits_wood import STATIONS, YEARS
from ..wood_rebuild import tag_made
from ..wood_recipe import RECIPES, RecipeError, calls, load
from ..wood_roles import chosen_species, species_schema
from ...materials.timber_scans import scan_for


MISFIT = 0.0005


def recipe_names():
    return sorted(name[:-5] for name in os.listdir(RECIPES) if name.endswith(".json"))


def param_field(key, entry):
    if entry.get("kind") == "stations":
        return array(point2("[fraction of the length, radius as a fraction of the largest]"), f"{key}: {entry['source']}", 0, STATIONS)
    if entry.get("kind") == "path":
        return array(array(number("Metres."), "[x, z] or [x, 0, z] in metres", 2, 3), f"{key}: {entry['source']}", 0, MAX_CURVE_POINTS)
    return number(f"{key}: {entry['source']}", 0.0, YEARS if key == "years" else PROP_DIMENSION)


def param_fields():
    fields = {}
    for name in recipe_names():
        for key, entry in load(name).get("params", {}).items():
            fields[key] = param_field(key, entry)
    return fields


def plan_wood_recipe(args, state):
    try:
        steps = calls(load(args["recipe"]), args["name"], args.get("params", {}), args.get("seed", 0), chosen_species(args.get("species")))
    except (RecipeError, KeyError, ValueError, BridgeError):
        return
    for tool, call_args in steps:
        if tool == "wood_stock":
            state.add("object", call_args["name"])
        elif tool == "wood_joint" and call_args.get("wedge"):
            state.add("object", f"{call_args['member']}_wedge")
        elif tool == "wood_assemble":
            state.add("object", call_args["name"])


def replay(ctx, recipe_name, prefix, params, seed, chosen=None):
    recipe = load(recipe_name)
    unknown = sorted(set(params) - set(recipe.get("params", {})))
    if unknown:
        raise bad_args(f"{recipe_name} has no parameter {', '.join(unknown)}; it has {', '.join(sorted(recipe.get('params', {})))}")
    try:
        steps = calls(recipe, prefix, params, seed, chosen)
    except RecipeError as error:
        raise bad_args(f"{recipe_name}: {error}") from error
    results = []
    before = set(bpy.data.objects.keys())
    for tool, args in steps:
        if tool not in COMMANDS:
            raise bad_args(f"{recipe_name} calls {tool}, which this bridge does not have")
        try:
            results.append((tool, run(ctx, tool, **args)))
        except Exception as error:
            raise bad_args(f"{recipe_name} call {len(results) + 1} {tool} on {args.get('name') or args.get('member')}: {error}") from error
    tag_made(before, recipe_name, prefix, params, seed, chosen)
    return recipe, results


@command(
    "wood_recipe",
    "Replay a woodworking recipe: the wood_ tool calls that make a piece (a Windsor chair, a ladder-back), with its cited dimensions or your own.",
    {
        "recipe": string("Recipe to replay.", recipe_names()),
        "name": ref(string("Prefix of the parts' names."), "object", CREATES),
        "params": described(obj(param_fields()), "Recipe parameters to set instead of the cited defaults (the result lists them with their ranges and sources)."),
        "seed": integer("Seed of the logs, boards and the makers' hand errors.", 0, MAX_SEED, 0),
        "species": species_schema(),
    },
    ["recipe", "name"],
    slow=True,
    plan=plan_wood_recipe,
    family="shapes",
    intents=("make a Windsor chair from its recipe", "an all-maple ladder-back chair", "build a ladder-back chair", "replay a woodworking recipe with other dimensions"),
    nearest=(("prop_family", "for a quick seeded chair, table or stool"),),
)
def wood_recipe(ctx, args):
    require_free_name(args["name"])
    recipe, results = replay(ctx, args["recipe"], args["name"], args.get("params", {}), args["seed"], chosen_species(args.get("species")))
    assembled = [result for tool, result in results if tool == "wood_assemble"]
    joints = [{"host": fit["host"], "member": fit["member"], "kind": fit["kind"], "fit": {"gap": fit["gap"], "penetration": fit["penetration"]}}
              for fit in assembled[-1]["joints"]] if assembled else [result for tool, result in results if tool == "wood_joint"]
    parts = {result["name"]: result for tool, result in results if tool in ("wood_stock", "wood_turn", "wood_shave", "wood_bend", "wood_saw", "wood_carve")}
    worst_gap = max((joint["fit"]["gap"] or 0.0 for joint in joints), default=0.0)
    worst_penetration = max((joint["fit"]["penetration"] for joint in joints), default=0.0)
    return {
        "recipe": args["recipe"],
        "title": recipe.get("title"),
        "calls": len(results),
        "parts": sorted(parts),
        "joints": len(joints),
        "worst_gap": worst_gap,
        "worst_penetration": worst_penetration,
        "misfits": [{"host": joint["host"], "member": joint["member"], "kind": joint["kind"], "fit": joint["fit"]} for joint in joints
                     if (joint["fit"]["gap"] or 0.0) > MISFIT or joint["fit"]["penetration"] > MISFIT],
        "params": {key: dict(entry, value=args.get("params", {}).get(key, entry["value"])) for key, entry in recipe.get("params", {}).items()},
        "species": species_of_parts(parts),
        "woven": [name for tool, result in results if tool == "wood_weave" for name in result.get("strands", [])],
        "outside_cited_range": outside_range(recipe, args.get("params", {})),
        "scans": {name: scan_for(ctx.workspace.root, name)[1] for name in species_of_parts(parts)},
    }


def outside_range(recipe, given):
    out = {}
    for key, value in given.items():
        entry = recipe.get("params", {}).get(key, {})
        if "low" in entry and "high" in entry and isinstance(value, (int, float)) and not entry["low"] <= value <= entry["high"]:
            out[key] = {"value": value, "low": entry["low"], "high": entry["high"]}
    return out


def species_of_parts(parts):
    out = {}
    for name in parts:
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.get("wood_frame"):
            out.setdefault(json.loads(obj["wood_frame"])["species"], []).append(name)
    return out
