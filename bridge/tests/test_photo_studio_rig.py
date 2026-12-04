import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

RIG = ("studio_key", "studio_fill", "studio_rim", "studio_sweep")


def placements():
    return {name: [round(value, 6) for value in bpy.data.objects[name].matrix_world.translation] for name in RIG}


def test_a_new_camera_for_the_same_subject_keeps_the_light_rig_until_asked_to_rebuild(bridge):
    bridge.ok("add_primitive", type="cylinder", name="vase", radius=0.1, depth=0.4, location=[0.2, -0.1, 0.2])
    first = bridge.ok("photo_studio", names=["vase"], view="three_quarter", camera="front_right", ratio=2.0)
    lit = placements()
    side = bridge.ok("photo_studio", names=["vase"], view="side", camera="side_on", ratio=8.0)
    assert placements() == lit and side["rig"]["kept"] and not first["rig"]["kept"]
    assert side["rig"]["ratio"] == 2.0 and side["lights"] == first["lights"] and side["replaced"] == []
    assert "front_right" in bpy.data.objects and "side_on" in bpy.data.objects
    for camera, azimuth in (("front_right", 35.0), ("side_on", 35.0)):
        assert json.loads(bpy.data.objects[camera]["studio_rig"])["azimuth"] == azimuth
    rebuilt = bridge.ok("photo_studio", names=["vase"], view="side", camera="side_lit", rebuild=True)
    assert not rebuilt["rig"]["kept"] and placements()["studio_key"] != lit["studio_key"]
    assert json.loads(bpy.data.objects["side_lit"]["studio_rig"])["azimuth"] == 90.0


def test_another_subject_gets_its_own_rig(bridge):
    bridge.ok("add_primitive", type="cube", name="box", size=0.3, location=[0.0, 0.0, 0.15])
    bridge.ok("add_primitive", type="cube", name="crate", size=0.6, location=[2.0, 0.0, 0.3])
    bridge.ok("photo_studio", names=["box"], camera="box_shot")
    lit = placements()
    other = bridge.ok("photo_studio", names=["crate"], camera="crate_shot")
    assert not other["rig"]["kept"] and placements()["studio_key"] != lit["studio_key"]
    bpy.data.objects["crate"].location.x += 0.5
    bpy.context.view_layer.update()
    assert not bridge.ok("photo_studio", names=["crate"], camera="crate_moved")["rig"]["kept"]


if __name__ == "__main__":
    run(globals())
