"""Stairs from the rise and going rules: every rise, going, 2R + G and pitch inside the cited ranges, the steps
adding up to the total rise, a quarter turn landing halfway, and stairs that break the rules refused."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.packs.interiors import building_standards, stair_rules


def test_rise_and_going_satisfy_the_rule(bridge):
    for total in (0.6, 1.4, 2.6, 2.8, 3.0, 3.3, 4.2):
        rule = stair_rules.solve(total)
        assert abs(rule["rise"] * rule["risers"] - total) < 1e-9, (total, rule)
        assert building_standards.within("stair_rise", rule["rise"]), rule
        assert building_standards.within("stair_going", rule["going"]), rule
        assert building_standards.within("stair_step_rule", 2.0 * rule["rise"] + rule["going"]), rule
        assert rule["pitch"] <= building_standards.STANDARDS["stair_pitch"].high, rule
    result = bridge.ok("stairs", rise=2.8)
    assert abs(result["step_rule"] - 0.63) < 0.005 and result["risers"] == 16, result
    top = max(v.co.z for v in bpy.data.objects["Stairs"].data.vertices)
    handrail = building_standards.value("handrail_height")
    assert 2.8 < top <= 2.8 + handrail + 0.1, top


def test_quarter_turn_has_a_landing_halfway(bridge):
    result = bridge.ok("stairs", name="Turn", rise=2.8, shape="quarter_turn", turn="right")
    assert [flight["risers"] for flight in result["flights"]] == [8, 8], result
    assert abs(result["landing"] - 1.4) < 1e-6
    ys = [v.co.y for v in bpy.data.objects["Turn"].data.vertices]
    assert min(ys) < -1.5, min(ys)
    assert result["balusters"] > 20


def test_stairs_that_break_the_rules_are_refused(bridge):
    bridge.refuse("stairs", "bad_args", rise=2.8, going=0.2)
    bridge.refuse("stairs", "bad_args", rise=2.8, riser=0.22, going=0.3)
    bridge.refuse("stairs", "bad_args", rise=2.8, handrail_height=0.7)


run(globals())
