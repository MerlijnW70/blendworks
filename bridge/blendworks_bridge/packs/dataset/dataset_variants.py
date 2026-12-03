import json
import os
import random

import bpy

from ...core.registry import COMMANDS
from ...core.schema import validate
from .dataset_scene import Heads

SOURCES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "variant_sources.json")
MOST_SEED = 2_000_000_000


def sources():
    with open(SOURCES_FILE, encoding="utf-8") as handle:
        return json.load(handle)["records"]


SOURCES = sources()


class Rebuildable:
    def __init__(self, head, source, record):
        self.head = head
        self.source = source
        self.record = record
        self.ranges = {}

    def args(self, record):
        args = {key: record[key] for key in self.source["keep"] if key in record and record[key] not in (None, {}, "")}
        args["name"] = record[self.source["name_from"]]
        if isinstance(args.get("species"), dict):
            args["species"] = ",".join(f"{role}={name}" for role, name in sorted(args["species"].items())) if args["species"] else None
            if args["species"] is None:
                del args["species"]
        return args


def rebuildable(scene, heads):
    found = []
    for head in sorted(heads):
        obj = scene.objects.get(head)
        if obj is None:
            continue
        for source in SOURCES:
            text = obj.get(source["property"])
            if text:
                found.append(Rebuildable(head, source, json.loads(text)))
                break
    return found


def remove_group(scene, head):
    owners = Heads(scene)
    doomed = [obj for obj in scene.objects if owners.of(obj) == head]
    meshes = [obj.data for obj in doomed if isinstance(obj.data, bpy.types.Mesh)]
    for obj in doomed:
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def run(ctx, item, record):
    head = bpy.data.objects.get(item.head)
    placed = head.matrix_world.copy() if head is not None else None
    remove_group(ctx.scene, item.head)
    ctx.view_layer.update()
    entry = COMMANDS[item.source["command"]]
    result = entry.run(ctx, validate(entry.schema, item.args(record)))
    rebuilt = bpy.data.objects.get(item.head)
    if rebuilt is not None and placed is not None:
        rebuilt.matrix_world = placed
    ctx.view_layer.update()
    return result


def varied(item, result, seed, variant):
    rng = random.Random(f"dataset-variant:{seed}:{variant}:{item.head}")
    record = json.loads(json.dumps(item.record))
    record[item.source["seed"]] = rng.randrange(MOST_SEED)
    ranged = record.setdefault(item.source["ranged"], {})
    for key, entry in sorted((result or {}).get(item.source["ranged"], {}).items()):
        low, high, value = entry.get("low"), entry.get("high"), entry.get("value")
        if all(isinstance(number, (int, float)) and not isinstance(number, bool) for number in (low, high, value)):
            ranged[key] = round(rng.uniform(low, high), 4)
    for key, choices in sorted(item.source.get("choices", {}).items()):
        if rng.random() < item.source.get("choice_share", 1.0):
            record[key] = {"all": rng.choice(choices)}
    return record


def described(record, item):
    return {"object": item.head, "command": item.source["command"], "args": item.args(record)}
