import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run


def stock(bridge, name, start, end, width, thickness, up):
    bridge.ok("wood_stock", name=name, species="oak", cut="flat_sawn", start=start, end=end, width=width, thickness=thickness, up=up, seed=1)


def codes(result, code):
    return [finding for finding in result["findings"] if finding["code"] == code]


def splayed_side_with_rail(bridge, lean):
    bridge.ok("new_scene")
    turn = math.radians(lean)
    stock(bridge, "side", [-0.3, 0.0, 0.0], [-0.3 + 0.6 * math.sin(turn), 0.0, 0.6 * math.cos(turn)], 0.2, 0.02, [math.cos(turn), 0.0, -math.sin(turn)])
    face = -0.3 + 0.3 * math.tan(turn) + 0.01 / math.cos(turn)
    stock(bridge, "rail", [face, 0.0, 0.3], [0.3, 0.0, 0.3], 0.07, 0.022, [0.0, 1.0, 0.0])
    bridge.ok("wood_joint", kind="square", host="side", member="rail", end="start", across_width=0.044, across_thickness=0.008, depth=0.012)
    return bridge.ok("wood_assemble", name="piece", names=["side", "rail"], uv=False)


def test_a_square_shoulder_in_a_splayed_side_is_reported_open_and_a_square_side_fits(bridge):
    square = splayed_side_with_rail(bridge, 0.0)
    assert square["misfits"] == [] and not codes(square, "open_joint"), square["findings"]
    splayed = splayed_side_with_rail(bridge, 5.0)
    opened = codes(splayed, "open_joint")
    assert opened and opened[0]["parts"] == ["rail", "side"] and opened[0]["gap_mm"] > 1.0, splayed["findings"]
    assert splayed["misfits"] and splayed["joints"][0]["gap"] > 0.001, splayed["joints"]


def post_in_board(bridge, shift):
    bridge.ok("new_scene")
    stock(bridge, "board", [-0.15, 0.0, 0.215], [0.15, 0.0, 0.215], 0.2, 0.03, [0.0, 0.0, 1.0])
    stock(bridge, "post", [0.0, 0.0, 0.0], [0.0, 0.0, 0.215], 0.03, 0.03, [1.0, 0.0, 0.0])
    bridge.ok("boolean", name="board", cutter="post", operation="difference", cutter_action="keep")
    if shift:
        bridge.ok("transform", name="post", location=[shift, 0.0, 0.0], relative=True)
    return bridge.ok("wood_assemble", name="piece", names=["board", "post"], uv=False)


def test_a_boolean_cut_socket_is_found_and_judged_as_a_joint(bridge):
    fitted = post_in_board(bridge, 0.0)
    found = [joint for joint in fitted["joints"] if joint.get("found")]
    assert len(found) == 1 and {found[0]["host"], found[0]["member"]} == {"board", "post"}, fitted["joints"]
    assert fitted["misfits"] == [] and codes(fitted, "found_joint"), fitted["findings"]
    assert not codes(fitted, "held_by_nothing"), fitted["findings"]
    shifted = post_in_board(bridge, 0.0015)
    assert shifted["misfits"] and codes(shifted, "tight_joint")[0]["penetration_mm"] > 1.0, shifted["findings"]


def hinged(bridge, leaf_at):
    bridge.ok("new_scene")
    stock(bridge, "back", [-0.1, 0.0, 0.01], [0.1, 0.0, 0.01], 0.1, 0.02, [0.0, 0.0, 1.0])
    bridge.ok("add_primitive", type="cube", name="leaf", size=0.04, location=[0.0, 0.0, 0.0205])
    bridge.ok("transform", name="leaf", scale=[1.0, 1.0, 0.025])
    bridge.ok("apply_transform", name="leaf")
    bridge.ok("wood_fasten", name="screw", kind="screw", parts=["back"], point=[0.0, 0.0, 0.021], direction=[0.0, 0.0, -1.0], size="#6")
    if leaf_at:
        bridge.ok("transform", name="leaf", location=[leaf_at, 0.0, 0.0205])
    return bridge.ok("wood_assemble", name="piece", names=["back", "leaf"], uv=False)


def test_a_hinge_screw_without_its_leaf_is_reported_and_a_seated_one_fits(bridge):
    seated = hinged(bridge, 0.0)
    screw = next(entry for entry in seated["fasteners"] if entry["name"] == "screw")
    assert screw["holds"] == ["back", "leaf"] and screw["fits"], seated["fasteners"]
    assert seated["misfits"] == [] and not codes(seated, "held_by_nothing"), seated["findings"]
    missing = hinged(bridge, 0.07)
    loose = codes(missing, "loose_fastener")
    assert loose and loose[0]["holds"] == ["back"], missing["findings"]


def strips(bridge, screwed):
    bridge.ok("new_scene")
    stock(bridge, "strip_a", [-0.15, 0.0, 0.01], [0.15, 0.0, 0.01], 0.1, 0.02, [0.0, 0.0, 1.0])
    stock(bridge, "strip_b", [-0.15, 0.1, 0.015], [0.15, 0.1, 0.015], 0.1, 0.02, [0.0, 0.0, 1.0])
    if screwed:
        bridge.ok("wood_fasten", name="screw", kind="screw", parts=["strip_b", "strip_a"], point=[0.0, 0.15, 0.015], direction=[0.0, -1.0, 0.0], size="#8")
    return bridge.ok("wood_assemble", name="piece", names=["strip_a", "strip_b"], uv=False)


def test_a_strip_lying_beside_another_is_held_by_nothing_until_it_is_fastened(bridge):
    loose = strips(bridge, False)
    assert [finding["parts"] for finding in codes(loose, "held_by_nothing")] == [["strip_b"]], loose["findings"]
    assert loose["load_path"]["held_by_nothing"] == ["strip_b"]
    fastened = strips(bridge, True)
    assert fastened["load_path"]["held_by_nothing"] == [] and not codes(fastened, "touching"), fastened["findings"]


def table(bridge, legs, top_from, lean=0.0):
    bridge.ok("new_scene")
    names = []
    for index, (x, y) in enumerate(legs):
        lift = 0.3 * math.tan(math.radians(lean)) if index == 0 else 0.0
        stock(bridge, f"leg_{index}", [x - lift, y, 0.0], [x, y, 0.3], 0.03, 0.03, [1.0, 0.0, 0.0])
        names.append(f"leg_{index}")
    stock(bridge, "top", [top_from, 0.0, 0.312], [top_from + 0.6, 0.0, 0.312], 0.3, 0.02, [0.0, 0.0, 1.0])
    return bridge.ok("wood_assemble", name="piece", names=names + ["top"], uv=False)


def test_a_table_stands_with_its_centre_of_mass_inside_its_feet_and_tips_when_it_is_outside(bridge):
    corners = [(-0.25, -0.1), (0.25, -0.1), (0.25, 0.1), (-0.25, 0.1)]
    standing = table(bridge, corners, -0.3)
    assert standing["stability"]["stands"] and standing["stability"]["margin"] > 0.05, standing["stability"]
    assert not codes(standing, "tips_over") and not codes(standing, "edge_foot"), standing["findings"]
    tipping = table(bridge, [(-0.28, -0.1), (-0.22, -0.1), (-0.22, 0.1), (-0.28, 0.1)], -0.3 + 0.9)
    assert not tipping["stability"]["stands"] and tipping["stability"]["margin"] < 0.0, tipping["stability"]
    assert codes(tipping, "tips_over"), tipping["findings"]


def test_a_square_cut_foot_on_a_leaning_leg_stands_on_its_edge_with_the_rise_reported(bridge):
    corners = [(-0.25, -0.1), (0.25, -0.1), (0.25, 0.1), (-0.25, 0.1)]
    leaning = table(bridge, corners, -0.3, lean=5.0)
    feet = codes(leaning, "edge_foot")
    assert [foot["parts"] for foot in feet] == [["leg_0"]], leaning["findings"]
    assert 2.0 < feet[0]["rise_mm"] < 3.2, feet


if __name__ == "__main__":
    run(globals())
