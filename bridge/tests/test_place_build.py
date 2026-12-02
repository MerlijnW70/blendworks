import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.places import place_relations, room_furniture
from blendworks_bridge.packs.places.place_calls import Calls
from blendworks_bridge.packs.places.room_build import Room

KITCHEN = {"place": "kitchen", "quality": "test", "seed": 11, "elements": [
    {"what": "a workbench"}, {"what": "a bucket on the workbench"}, {"what": "a hammer on the workbench"}, {"what": "a stool"}, {"what": "a crate"}]}
PRODUCT = {"place": "product", "quality": "test", "seed": 4, "elements": [{"what": "a crate"}, {"what": "a display stand under the crate"}]}


def furnished(bridge, plan):
    completed = bridge.ok("compose_place", plan=plan, action="complete")["plan"]
    bridge.ok("new_scene")
    calls = Calls(SimpleNamespace(handler=bridge.handler))
    site = Room(calls, completed)
    return site, room_furniture.furnish(site), calls


def test_things_stand_on_their_support_or_the_floor_within_tolerance(bridge):
    site, made, calls = furnished(bridge, KITCHEN)
    relations = {entry["object"]: entry for entry in made["relations"]}
    assert relations["bucket"]["on"] == "workbench" and relations["hammer"]["on"] == "workbench"
    assert relations["stool"]["on"] == relations["crate"]["on"] == "floor"
    for entry in made["relations"]:
        assert entry["holds"], entry
    top = place_relations.top_of("workbench")
    assert abs(place_relations.lowest_of("bucket") - top) <= place_relations.TOLERANCE
    bucket, hammer = place_relations.centre_of("bucket"), place_relations.centre_of("hammer")
    assert numpy.hypot(*(bucket[:2] - hammer[:2])) > 0.2
    traced = {entry["object"]: entry["element"] for entry in calls.traced()}
    assert traced["bucket"] == "a bucket on the workbench" and traced["workbench"] == "a workbench"


def test_a_relation_that_does_not_hold_is_reported(bridge):
    site, made, calls = furnished(bridge, KITCHEN)
    bpy.data.objects["bucket"].location.z += 0.3
    entry = next(entry for entry in place_relations.check(site.placed) if entry["object"] == "bucket")
    assert not entry["holds"] and abs(entry["gap"] - 0.3) < 0.01


def stats(path):
    image = bpy.data.images.load(path, check_existing=False)
    pixels = numpy.empty(image.size[0] * image.size[1] * image.channels, dtype=numpy.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(-1, 4)[:, :3].mean(axis=0)


def test_the_same_plan_and_seed_give_the_same_objects_and_image(bridge):
    hashes, images, logs = [], [], []
    for index in range(2):
        result = bridge.ok("compose_place", plan=PRODUCT)
        hashes.append(result["object_hash"])
        logs.append([entry["cmd"] for entry in result["commands"]])
        path = f"product-{index}.png"
        bridge.ok("render_final", path=path, camera=result["shots"][0]["camera"], width=96, height=54, samples=4, device="cpu", preview=False)
        images.append(stats(os.path.join(bridge.workspace, path)))
    assert hashes[0] == hashes[1] and logs[0] == logs[1]
    assert numpy.abs(images[0] - images[1]).max() < 0.02
    other = bridge.ok("compose_place", plan=dict(PRODUCT, elements=[{"what": "a bucket"}]))
    assert other["object_hash"] != hashes[0]


run(globals())
