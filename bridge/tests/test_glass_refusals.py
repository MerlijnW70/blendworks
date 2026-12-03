import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run


def gathered(bridge, name):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name=name, glass="soda_lime", mass=40, temperature=1000)


def opened(bridge, name):
    gathered(bridge, name)
    bridge.ok("glass_blow", name=name, pressure=3000, diameter=0.05, seconds=30, reheat_seconds=15)
    bridge.ok("glass_open", name=name, crack_off=0.85, rim_diameter=0.05, start=0.6)


def test_a_gather_heavier_than_a_blower_can_hold_is_refused(bridge):
    bridge.ok("new_scene")
    message = bridge.refuse("glass_gather", "bad_args", name="heavy", glass="soda_lime", mass=50000)
    assert "glass_most_mass" in message, message


def test_a_blow_without_a_target_is_refused(bridge):
    gathered(bridge, "aimless")
    message = bridge.refuse("glass_blow", "bad_args", name="aimless", pressure=3000)
    assert "diameter, volume or length" in message, message


def test_a_clear_casing_over_a_clear_gather_is_refused(bridge):
    gathered(bridge, "clear")
    message = bridge.refuse("glass_case", "bad_args", name="clear", side="outer", mass=20)
    assert "one gather" in message, message


def test_a_paddle_without_a_base_diameter_is_refused(bridge):
    gathered(bridge, "paddled")
    message = bridge.refuse("glass_shape", "bad_args", name="paddled", tool="paddle")
    assert "diameter" in message, message


def test_canes_on_an_opened_piece_are_refused(bridge):
    opened(bridge, "late")
    message = bridge.refuse("glass_cane", "bad_args", name="late")
    assert "before glass_open" in message, message


def test_cracking_off_almost_the_whole_bubble_is_refused(bridge):
    gathered(bridge, "moil")
    bridge.ok("glass_blow", name="moil", pressure=3000, diameter=0.05, seconds=30, reheat_seconds=15)
    message = bridge.refuse("glass_open", "bad_args", name="moil", crack_off=0.1, rim_diameter=0.05)
    assert "glass_least_crack_off" in message, message


def test_a_draw_shorter_than_a_tenth_of_a_second_is_refused(bridge):
    gathered(bridge, "quick")
    message = bridge.refuse("glass_pull", "bad_args", name="quick", seconds=0.01)
    assert "glass_least_seconds" in message, message


def test_more_prunts_than_fit_round_a_vessel_are_refused(bridge):
    opened(bridge, "crowded")
    message = bridge.refuse("glass_attach", "bad_args", name="crowded", kind="prunt", count=500)
    assert "glass_most_applied" in message, message


def test_twisting_past_the_tearing_point_is_refused(bridge):
    gathered(bridge, "wrung")
    message = bridge.refuse("glass_twist", "bad_args", name="wrung", turns=100.0)
    assert "glass_most_turns" in message, message


def test_ageing_past_the_oldest_glass_is_refused(bridge):
    opened(bridge, "ancient")
    message = bridge.refuse("glass_age", "bad_args", name="ancient", years=9000, setting="burial")
    assert "glass_most_years" in message, message


def test_a_studio_for_a_missing_piece_is_refused(bridge):
    bridge.ok("new_scene")
    message = bridge.refuse("glass_studio", "bad_args", name="nowhere")
    assert "glass_gather" in message, message


def test_exporting_an_object_that_is_no_glass_piece_is_refused(bridge):
    bridge.ok("new_scene")
    bridge.ok("add_primitive", type="cube", name="block")
    bridge.refuse("glass_export", "bad_args", name="block", path="block.glb")


def test_an_unknown_recipe_is_refused(bridge):
    bridge.ok("new_scene")
    message = bridge.refuse("glass_recipe", "bad_args", recipe="glass_shoe", name="shoe")
    assert "glass_shoe" in message, message


def blown(bridge, name):
    gathered(bridge, name)
    bridge.ok("glass_blow", name=name, pressure=3000, diameter=0.05, seconds=30, reheat_seconds=15)


def test_jacks_that_squeeze_the_neck_shut_are_refused_with_the_fix(bridge):
    blown(bridge, "jacked")
    message = bridge.refuse("glass_shape", "bad_args", name="jacked", tool="jacks", at=0.95, width=0.12, diameter=0.003)
    assert "bore has closed" in message and "wider than twice its wall thickness" in message, message


def test_a_rim_narrower_than_its_wall_is_refused_with_the_fix(bridge):
    blown(bridge, "pinched")
    message = bridge.refuse("glass_open", "bad_args", name="pinched", crack_off=0.55, rim_diameter=0.002)
    assert "bore has closed" in message and "rim_diameter" in message, message


def test_a_block_that_closes_the_bore_is_refused_with_the_fix(bridge):
    blown(bridge, "blocked")
    message = bridge.refuse("glass_shape", "bad_args", name="blocked", tool="block", form="cone", size=0.012)
    assert "bore has closed" in message, message


if __name__ == "__main__":
    run(globals())
