import json
import os

RECIPES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recipes")


def recipe_names():
    return sorted(name[:-5] for name in os.listdir(RECIPES) if name.endswith(".json"))


def load(name):
    with open(os.path.join(RECIPES, f"{name}.json"), encoding="utf-8") as handle:
        return json.load(handle)


def calls(recipe, name, location):
    steps = []
    for step in recipe["calls"]:
        args = dict(step["args"], name=name)
        if step["tool"] == "glass_gather":
            args["location"] = list(location)
        steps.append((step["tool"], args))
    return steps
