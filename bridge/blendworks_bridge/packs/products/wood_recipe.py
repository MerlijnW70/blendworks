import ast
import json
import math
import os
import random
import re

import numpy

from .wood_recipe_shapes import at_height, below, fitted, highest_at_x, meeting, ring_at, turning
from .wood_roles import species_for

RECIPES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recipes")
TOOLS = ("wood_stock", "wood_turn", "wood_shave", "wood_bend", "wood_saw", "wood_carve", "wood_joint", "wood_finish", "wood_assemble", "wood_age", "wood_weave", "wood_rive", "wood_fasten")
MOST_STEPS = 5000
PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


def as_array(value):
    return numpy.asarray(value, dtype=float)


def listed(value):
    return [listed(item) for item in value] if isinstance(value, (list, tuple, numpy.ndarray)) else float(value)


def arc(cx, cy, rx, ry, start, end, count):
    angles = numpy.radians(numpy.linspace(start, end, int(count)))
    return [[cx + rx * math.cos(a), cy + ry * math.sin(a)] for a in angles]


def lerp(a, b, t):
    return listed(as_array(a) + (as_array(b) - as_array(a)) * t)


def polyline_length(points):
    points = as_array(points)
    return float(numpy.sum(numpy.linalg.norm(points[1:] - points[:-1], axis=1)))


def point_along(points, t):
    points = as_array(points)
    steps = numpy.linalg.norm(points[1:] - points[:-1], axis=1)
    target = float(t) * float(steps.sum())
    for index, step in enumerate(steps):
        if target <= step or index == len(steps) - 1:
            return listed(points[index] + (points[index + 1] - points[index]) * (min(target / step, 1.0) if step > 0 else 0.0))
        target -= step
    return listed(points[-1])


def spline(points, per_span):
    points = as_array(points)
    padded = numpy.vstack([2 * points[0] - points[1], points, 2 * points[-1] - points[-2]])
    out = []
    for index in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[index - 1:index + 3]
        for step in range(int(per_span)):
            t = step / per_span
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(points[-1])
    return listed(out)


def ray_to_z(start, end, z):
    a, b = as_array(start), as_array(end)
    t = (z - a[2]) / (b[2] - a[2])
    return listed(a + (b - a) * t)


def jitter(key, amount):
    return random.Random(f"recipe:{key}").uniform(-amount, amount)


FUNCTIONS = {
    "jitter": jitter,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "atan2": math.atan2, "sqrt": math.sqrt, "radians": math.radians, "degrees": math.degrees,
    "min": min, "max": max, "abs": abs, "round": round, "int": int, "float": float, "len": len, "range": lambda n: list(range(int(n))),
    "arc": arc, "lerp": lerp, "spline": spline, "length": polyline_length, "along": point_along, "at_z": ray_to_z,
    "add": lambda a, b: listed(as_array(a) + as_array(b)), "sub": lambda a, b: listed(as_array(a) - as_array(b)),
    "scale": lambda a, s: listed(as_array(a) * s), "norm": lambda a: float(numpy.linalg.norm(as_array(a))),
    "unit": lambda a: listed(as_array(a) / numpy.linalg.norm(as_array(a))), "concat": lambda *parts: [item for part in parts for item in part],
    "reverse": lambda items: list(reversed(items)), "xyz": lambda point, z: [float(point[0]), float(point[1]), float(z)],
    "mirror_x": lambda point: [-float(point[0])] + [float(value) for value in point[1:]],
    "turning": turning, "below": below, "ring_at": ring_at, "fitted": fitted, "highest_at_x": highest_at_x, "at_height": at_height, "meeting": meeting,
}
OPERATORS = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b, ast.Pow: lambda a, b: a ** b,
             ast.Mod: lambda a, b: a % b, ast.FloorDiv: lambda a, b: a // b}
COMPARE = {ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b, ast.Eq: lambda a, b: a == b}


class RecipeError(ValueError):
    pass


def evaluate(node, names):
    if isinstance(node, ast.Expression):
        return evaluate(node.body, names)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str, bool)):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in names:
            raise RecipeError(f"unknown name {node.id}")
        return names[node.id]
    if isinstance(node, (ast.List, ast.Tuple)):
        return [evaluate(item, names) for item in node.elts]
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](evaluate(node.left, names), evaluate(node.right, names))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -evaluate(node.operand, names)
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE:
        return COMPARE[type(node.ops[0])](evaluate(node.left, names), evaluate(node.comparators[0], names))
    if isinstance(node, ast.IfExp):
        return evaluate(node.body, names) if evaluate(node.test, names) else evaluate(node.orelse, names)
    if isinstance(node, ast.Subscript):
        return evaluate(node.value, names)[int(evaluate(node.slice, names))]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and not node.keywords:
        return FUNCTIONS[node.func.id](*[evaluate(arg, names) for arg in node.args])
    raise RecipeError(f"a recipe expression may only use numbers, names, lists, arithmetic and {', '.join(sorted(FUNCTIONS))}")


def value_of(item, names):
    if isinstance(item, str) and item.startswith("="):
        try:
            return evaluate(ast.parse(item[1:], mode="eval"), names)
        except RecipeError:
            raise
        except Exception as error:
            raise RecipeError(f"{item}: {error}") from error
    if isinstance(item, str) and "{" in item:
        return PLACEHOLDER.sub(lambda match: text_of(value_of("=" + match.group(1), names)), item)
    if isinstance(item, list):
        return [value_of(entry, names) for entry in item]
    if isinstance(item, dict):
        return {key: value_of(entry, names) for key, entry in item.items()}
    return item


def text_of(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def plain(value):
    if isinstance(value, numpy.generic):
        return value.item()
    if isinstance(value, list):
        return [plain(item) for item in value]
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    return value


def expanded(steps, names, out):
    for step in steps:
        if len(out) > MOST_STEPS:
            raise RecipeError(f"a recipe makes at most {MOST_STEPS} tool calls")
        if "let" in step:
            for key, expression in step["let"]:
                names[key] = value_of(expression, names)
        elif "append" in step:
            names[step["append"]] = list(names.get(step["append"], [])) + [value_of(step["value"], names)]
        elif "repeat" in step:
            loop = step["repeat"]
            for index in range(int(value_of(loop["count"], names))):
                names[loop["var"]] = index
                expanded(step["steps"], names, out)
        elif "tool" in step:
            if step["tool"] not in TOOLS:
                raise RecipeError(f"a recipe calls only the wood tools: {', '.join(TOOLS)}")
            out.append((step["tool"], plain(value_of(step["args"], names))))
        else:
            raise RecipeError(f"a recipe step has let, append, repeat or tool: {json.dumps(step)[:120]}")
    return out


def recipe_exists(name):
    return os.path.isfile(os.path.join(RECIPES, f"{name}.json"))


def load(name, seen=()):
    path = os.path.join(RECIPES, f"{name}.json")
    if not os.path.isfile(path):
        raise RecipeError(f"no recipe {name}; there are {', '.join(sorted(n[:-5] for n in os.listdir(RECIPES) if n.endswith('.json')))}")
    if name in seen:
        raise RecipeError(f"recipe {name} extends itself")
    with open(path, encoding="utf-8") as handle:
        recipe = json.load(handle)
    if recipe.get("extends"):
        base = load(recipe["extends"], seen + (name,))
        recipe = dict(base, **{key: value for key, value in recipe.items() if key not in ("params", "steps")},
                      params=dict(base.get("params", {}), **recipe.get("params", {})), steps=base["steps"] + recipe.get("steps", []))
    return recipe


def calls(recipe, prefix, dims, seed, chosen=None):
    names = {key: (entry["value"] if isinstance(entry, dict) else entry) for key, entry in recipe.get("params", {}).items()}
    names.update(dims)
    names["prefix"] = prefix
    names["seed"] = seed
    return [with_species(tool, args, prefix, chosen) for tool, args in expanded(recipe["steps"], names, [])]


def with_species(tool, args, prefix, chosen):
    if tool != "wood_stock" or not chosen:
        return tool, args
    wanted = species_for(args["name"][len(prefix):], chosen)
    return tool, (dict(args, species=wanted) if wanted else args)
