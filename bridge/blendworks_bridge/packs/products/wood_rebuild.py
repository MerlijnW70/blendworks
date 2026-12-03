import json

import bpy
from mathutils import Vector

from .wood_recipe import load

TAG = "wood_recipe"


def tag_made(before, recipe_name, prefix, params, seed, chosen, finish=None):
    record = json.dumps({"recipe": recipe_name, "prefix": prefix, "params": params, "seed": seed, "species": chosen, "finish": finish})
    for obj in bpy.data.objects:
        if obj.name not in before:
            obj[TAG] = record


def recipe_of(name):
    obj = bpy.data.objects.get(name)
    if obj is None or not obj.get(TAG):
        return None
    return json.loads(obj[TAG])


def role_param(made, name, kind):
    role = name[len(made["prefix"]) + 1:]
    for key, entry in load(made["recipe"]).get("params", {}).items():
        if entry.get("kind") == kind and role in entry.get("parts", []):
            return key, entry
    return None, None


def removed(obj):
    data = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if isinstance(data, bpy.types.Mesh) and data.users == 0:
        bpy.data.meshes.remove(data)


def rebuilt_by_recipe(ctx, name, kind, value, replay):
    made = recipe_of(name)
    if made is None:
        return None
    key, entry = role_param(made, name, kind)
    if key is None:
        return None
    root = bpy.data.objects.get(made["prefix"])
    location = Vector(root.location) if root is not None else None
    for obj in [obj for obj in bpy.data.objects if obj.get(TAG) and json.loads(obj[TAG])["prefix"] == made["prefix"]]:
        removed(obj)
    ctx.view_layer.update()
    params = dict(made["params"], **{key: [list(map(float, point)) for point in value]})
    _, results = replay(ctx, made["recipe"], made["prefix"], params, made["seed"], made["species"], made.get("finish"))
    if location is not None and made["prefix"] in bpy.data.objects:
        bpy.data.objects[made["prefix"]].location = location
    return {"name": name, "rebuilt": {"recipe": made["recipe"], "prefix": made["prefix"], "param": key, "parts": [f"{made['prefix']}_{part}" for part in entry["parts"]],
                                      "calls": len(results), "source": entry["source"]}}
