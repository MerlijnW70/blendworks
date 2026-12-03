import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

WOOD = ("windsor_sack_back", "ladder_back", "shaker_rocker", "rustic_stool", "bentwood_cafe", "danish_wishbone")
GLASS = ("winged_goblet", "cased_vase", "cut_crystal_bowl")


def test_the_wood_recipes_build_through_the_joint_checks_with_no_misfit(bridge):
    for recipe in WOOD:
        bridge.ok("new_scene")
        reply = bridge.call("wood_recipe", recipe=recipe, name="piece")
        assert reply["ok"], (recipe, reply.get("error"))
        assert reply["result"]["misfits"] == [], (recipe, reply["result"]["misfits"])
        assert "laws" not in reply["receipt"], (recipe, reply["receipt"]["laws"])
        assert reply["receipt"]["fingerprint"].startswith("0x")


def test_the_danish_splat_meets_its_top_rail_without_passing_into_it(bridge):
    bridge.ok("new_scene")
    reply = bridge.call("wood_recipe", recipe="danish_wishbone", name="piece")
    assert reply["ok"], reply.get("error")
    splat = [joint for joint in reply["result"]["misfits"] if joint["member"] == "piece_splat"]
    assert splat == [] and reply["result"]["worst_penetration"] <= 0.0005, reply["result"]["misfits"]


def test_the_glass_recipes_keep_every_law(bridge):
    for recipe in GLASS:
        bridge.ok("new_scene")
        reply = bridge.call("glass_recipe", recipe=recipe, name="piece")
        assert reply["ok"], (recipe, reply.get("error"))
        assert "laws" not in reply["receipt"], (recipe, reply["receipt"]["laws"])


if __name__ == "__main__":
    run(globals())
