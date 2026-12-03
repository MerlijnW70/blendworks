import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run


def stool(bridge):
    bridge.ok("new_scene")
    outline = [[0.15, 0.0], [0.0, 0.15], [-0.15, 0.0], [0.0, -0.15]]
    bridge.ok("wood_stock", name="top", species="elm", cut="flat_sawn", start=[-0.16, 0, 0.42], end=[0.16, 0, 0.42], width=0.32, thickness=0.04, up=[0, 0, 1], seed=1)
    bridge.ok("wood_saw", name="top", outline=outline)
    names = ["top"]
    for index, (x, y) in enumerate([(0.07, 0.0), (-0.07, 0.0), (0.0, 0.07)]):
        name = f"leg_{index}"
        bridge.ok("wood_stock", name=name, species="ash", cut="riven", start=[x * 2.0, y * 2.0, 0.0], end=[x, y, 0.46], width=0.036, thickness=0.036, seed=index)
        bridge.ok("wood_turn", name=name, profile="swelled", diameter=0.032, seed=index)
        bridge.ok("wood_joint", kind="tapered", host="top", member=name, end="end", through=True, wedge=True)
        names += [name, f"{name}_wedge"]
    bridge.ok("wood_finish", names=names, finish="varnish")
    return names


def test_a_stool_is_assembled_aged_and_exported_as_a_game_asset(bridge):
    names = stool(bridge)
    assembled = bridge.ok("wood_assemble", name="stool", names=names)
    assert assembled["worst_penetration"] < 3e-4 and len(assembled["on_the_floor"]) == 3, assembled
    aged = bridge.ok("wood_age", names=names, years=60, contacts=[{"kind": "body", "point": [0, 0, 0.44], "radius": 0.1, "per_day": 4, "facing": [0, 0, 1]}])
    assert aged["parts"]["top"]["wear"]["max"] > 0.5 and bpy.data.objects["top"]["checks"] > 0.5
    exported = bridge.ok("wood_export", name="stool", path="stool.glb", size=256, ratios=[0.5])
    assert [level["triangles"] for level in exported["levels"]][0] > exported["levels"][1]["triangles"] > 0
    assert os.path.isfile(os.path.join(bridge.workspace, "stool.glb")) and os.path.isfile(os.path.join(bridge.workspace, "stool_LOD1.glb"))


def test_a_woven_seat_spans_its_rails_and_sags_with_age(bridge):
    bridge.ok("new_scene")
    corners = {"fl": (-0.22, -0.19), "fr": (0.22, -0.19), "br": (0.17, 0.19), "bl": (-0.17, 0.19)}
    for name, (a, b, z) in {"front": ("fl", "fr", 0.42), "right": ("fr", "br", 0.40), "back": ("br", "bl", 0.42), "left": ("bl", "fl", 0.40)}.items():
        (xa, ya), (xb, yb) = corners[a], corners[b]
        bridge.ok("wood_stock", name=f"rail_{name}", species="hickory", cut="riven", start=[xa, ya, z], end=[xb, yb, z], width=0.028, thickness=0.028)
        bridge.ok("wood_shave", name=f"rail_{name}", shape="round", width=0.024, thickness=0.024)
    rails = ["rail_front", "rail_right", "rail_back", "rail_left"]
    new = bridge.ok("wood_weave", name="seat", rails=rails, material="tape", pattern="twill", years=0)
    assert new["warps"] >= 8 and new["wefts"] >= 8 and new["gussets"] > 0 and new["sag"] == 0.0, new
    tops = [max((bpy.data.objects[name].matrix_world @ vertex.co).z for vertex in bpy.data.objects[name].data.vertices) for name in new["strands"]]
    assert 0.42 < min(tops) and max(tops) < 0.47, (min(tops), max(tops))
    old = bridge.ok("wood_weave", name="old", rails=rails, material="cord", years=60)
    assert old["sag"] > 0.005
    bridge.refuse("wood_weave", "bad_args", name="bad", rails=["rail_front", "rail_right", "rail_back", "missing"])


def test_a_recipe_replays_with_its_own_parameters(bridge):
    for count in (7,):
        bridge.ok("new_scene")
        made = bridge.ok("wood_recipe", recipe="windsor_sack_back", name="w", params={"years": 0.5, "spindles": count})
        assert len([name for name in made["parts"] if "_spindle_" in name]) == count and not made["misfits"], (count, made["misfits"])
    bridge.refuse("wood_recipe", "bad_args", recipe="windsor_sack_back", name="v", params={"spindles": 1})


def test_the_wood_tools_refuse_what_a_maker_cannot_do(bridge):
    bridge.ok("new_scene")
    bridge.refuse("wood_stock", "bad_args", name="nothing", start=[0, 0, 0], end=[0, 0, 0])
    bridge.ok("wood_stock", name="blank", species="oak", cut="riven", start=[0, 0, 0], end=[0, 0, 0.3], width=0.03, thickness=0.03)
    bridge.refuse("wood_turn", "bad_args", name="blank", diameter=0.05)
    bridge.refuse("wood_shave", "bad_args", name="blank", width=0.05, thickness=0.05)
    bridge.refuse("wood_saw", "bad_args", name="blank", outline=[[0, 0], [1, 0], [1, 1]])
    bridge.refuse("wood_carve", "bad_args", name="blank")
    bridge.refuse("wood_bend", "bad_args", name="blank", form=[[0, 1, 0], [0.5, 1, 0.5], [1, 1, 0]])
    bridge.refuse("wood_joint", "bad_args", kind="round", host="blank", member="blank", wedge=True)
    bridge.refuse("wood_finish", "bad_args", names=["missing"])
    bridge.refuse("wood_assemble", "bad_args", name="blank", names=["blank"])
    bridge.refuse("wood_age", "bad_args", names=["missing"])
    bridge.refuse("wood_export", "bad_args", name="missing", path="x.glb")
    bridge.refuse("wood_rive", "bad_args", name="blank")
    bridge.refuse("wood_fasten", "bad_args", name="screw", parts=["blank"], point=[1.0, 1.0, 0.15], direction=[1.0, 0.0, 0.0])


run(globals())
