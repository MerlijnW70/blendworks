import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.core.errors import BridgeError
from blendworks_bridge.packs.modelling.refusals import detail

PINNED = "0xafbff02a429592b8"


def build(bridge):
    bridge.ok("new_scene")
    receipts = []
    for args in ({"type": "cube", "name": "Block", "size": 0.5, "location": [0.25, -1.0, 0.25]},
                 {"type": "cylinder", "name": "Post", "radius": 0.05, "depth": 1.2, "location": [1.0, 0.0, 0.6], "segments": 24},
                 {"type": "torus", "name": "Ring", "radius": 0.3, "minor_radius": 0.04, "location": [0.0, 1.0, 0.04]}):
        receipts.append(bridge.call("add_primitive", **args)["receipt"])
    receipts.append(bridge.call("transform", name="Post", rotation=[0.0, 12.0, 30.0])["receipt"])
    receipts.append(bridge.call("duplicate", name="Ring", new_name="Ring2", offset=[0.0, 0.0, 0.1])["receipt"])
    return receipts


def test_the_same_calls_give_the_same_fingerprints_and_the_pinned_one(bridge):
    first, second = build(bridge), build(bridge)
    assert [entry["fingerprint"] for entry in first] == [entry["fingerprint"] for entry in second]
    assert [entry["changed"] for entry in first] == [["Block"], ["Post"], ["Ring"], ["Post"], ["Ring2"]]
    assert len({entry["fingerprint"] for entry in first}) == 5
    assert bridge.ok("scene_info")["fingerprint"] == first[-1]["fingerprint"]
    assert first[-1]["fingerprint"] == PINNED, first[-1]["fingerprint"]


def test_a_dry_call_predicts_the_receipt_and_changes_nothing(bridge):
    bridge.ok("new_scene")
    before = bridge.ok("scene_info")["fingerprint"]
    dry = bridge.ok("add_primitive", type="cube", name="Box", dry=True)
    assert dry["dry"] is True and dry["would"]["name"] == "Box" and dry["would_change"] == ["Box"]
    assert "Box" not in bpy.data.objects and bridge.ok("scene_info")["fingerprint"] == before
    real = bridge.call("add_primitive", type="cube", name="Box")
    assert real["receipt"]["fingerprint"] == dry["would_fingerprint"]
    note = bridge.ok("export", path="box.glb", dry=True)
    assert note["checked"] == "arguments" and not os.path.exists(os.path.join(bridge.workspace, "box.glb"))


def test_expect_refuses_a_call_on_a_scene_that_changed(bridge):
    bridge.ok("new_scene")
    seen = bridge.ok("scene_info")["fingerprint"]
    bridge.ok("add_primitive", type="cube", name="Box", expect=seen)
    reply = bridge.call("add_primitive", type="cube", name="Other", expect=seen)
    detail = reply["error"]["detail"]
    assert not reply["ok"] and detail["code"] == "state" and detail["at"] == "expect" and detail["required"] == seen and detail["got"] != seen
    assert "Other" not in bpy.data.objects
    bridge.refuse("add_primitive", "bad_args", type="cube", name="Other", expect="yesterday")


def test_every_refusal_names_its_family_place_value_rule_and_fix(bridge):
    bridge.ok("new_scene")
    bridge.ok("add_primitive", type="cube", name="Box")
    argument = bridge.call("add_primitive", type="sphere", radius=-1.0)["error"]["detail"]
    assert argument["code"] == "argument" and argument["at"] == "args.radius" and argument["got"] == -1.0 and argument["required"] and argument["hint"]
    reference = bridge.call("transform", name="Missing", location=[0.0, 0.0, 1.0])["error"]["detail"]
    assert reference["code"] == "reference" and reference["at"] == "transform" and "Missing" in reference["hint"]
    geometry = bridge.call("attach", name="Box", target="Box")["error"]["detail"]
    assert geometry["code"] == "geometry" and geometry["at"] == "target"
    for detail in (argument, reference, geometry):
        assert set(detail) == {"code", "at", "got", "required", "hint"}


def test_a_tool_fault_reaches_the_agent_as_a_coded_state_error(bridge):
    try:
        try:
            raise IndexError("list index out of range")
        except IndexError as error:
            raise BridgeError("failed", f"bevel failed: IndexError: {error}") from error
    except BridgeError as wrapped:
        found = detail(wrapped, "bevel")
    assert found["code"] == "state" and found["at"] == "bevel" and found["got"] == "IndexError: list index out of range"
    assert "rolled back" in found["hint"] and found["required"]


if __name__ == "__main__":
    run(globals())
