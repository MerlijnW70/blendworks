"""Container families build sound: glass sized to its capacity with a threaded finish and closure, a nailed crate, a riveted pail."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from prop_helpers import assert_sound, build

CASES = [("container/bottle", None), ("container/bottle", 7), ("container/jar", None), ("container/jar", 2), ("container/crate", None),
         ("container/crate", 1), ("container/bucket", None), ("container/bucket", 6)]
HEADROOM = (1.03, 1.07)


def test_every_container_variant_is_sound(bridge):
    for kind, seed in CASES:
        bridge.ok("new_scene")
        assert_sound(build(bridge, kind, seed), kind)


def test_glass_holds_its_nominal_fill_with_headroom_and_the_closure_is_threaded(bridge):
    for kind, closure in (("container/bottle", "cap"), ("container/jar", "lid")):
        for seed in (None, 3, 8):
            bridge.ok("new_scene")
            result = build(bridge, kind, seed)
            notes = result["notes"]
            ratio = notes["capacity_brimful_l"] / notes["nominal_l"]
            assert HEADROOM[0] <= ratio <= HEADROOM[1], (kind, seed, ratio)
            joint = next(joint for joint in result["checks"]["joints"] if joint["member"] == closure)
            assert joint["gap"] is not None and joint["gap"] <= 0.0005 and joint["penetration"] <= 0.0003, joint
            cap = bpy.data.objects[f"prop_{closure}"]
            lowest = min((cap.matrix_world @ vertex.co).z for vertex in cap.data.vertices)
            neck = bpy.data.objects[f"prop_{kind.split('/')[1]}"]
            top = max((neck.matrix_world @ vertex.co).z for vertex in neck.data.vertices)
            assert top - lowest > notes["finish"]["H"] * 0.8, (kind, top - lowest)


def test_the_crate_is_nailed_and_the_bucket_riveted(bridge):
    crate = build(bridge, "container/crate", None)
    nailed = [joint for joint in crate["checks"]["joints"] if joint["kind"] == "nailed"]
    assert crate["notes"]["nails"] >= 16 and nailed and all(joint["gap"] <= 0.0005 for joint in nailed), nailed[:3]
    bridge.ok("new_scene")
    bucket = build(bridge, "container/bucket", None)
    kinds = {joint["kind"] for joint in bucket["joints"]}
    assert {"riveted", "hooked into the ear", "threaded on the bail"} <= kinds, kinds
    nominal = bucket["variant"]["dimensions"]["volume"]
    assert abs(bucket["notes"]["capacity_l"] - nominal) <= 0.02 * nominal, (bucket["notes"], nominal)
    pail = bpy.data.objects["prop_pail"]
    rim = max((pail.matrix_world @ vertex.co).z for vertex in pail.data.vertices)
    assert abs(rim - bucket["notes"]["height"]) < 0.002, (rim, bucket["notes"])


run(globals())
