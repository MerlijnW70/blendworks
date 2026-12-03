import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from mathutils import Vector

from harness import run


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def box_middle(name):
    points = world(name)
    return (points.min(axis=0) + points.max(axis=0)) / 2.0


def test_a_new_part_turns_about_its_own_middle_not_the_world_origin(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="back", species="oak", cut="quarter_sawn", start=[0.4, 1.2, 0.45], end=[0.4, 1.2, 1.05], width=0.4, thickness=0.02, up=[0, 1, 0])
    middle = box_middle("back")
    assert numpy.allclose(numpy.array(bpy.data.objects["back"].matrix_world.translation), middle, atol=1e-6)
    bridge.ok("transform", name="back", rotation=[10.0, 0.0, 0.0])
    assert numpy.allclose(box_middle("back")[[0, 2]], middle[[0, 2]], atol=0.01)
    assert abs(box_middle("back")[1] - middle[1]) < 0.01


def test_a_moved_part_bends_onto_its_form_in_world_space(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="rail", species="ash", cut="riven", start=[-0.3, 0.0, 0.0], end=[0.3, 0.0, 0.0], width=0.02, thickness=0.02, up=[0, 0, 1])
    bridge.ok("transform", name="rail", location=[2.0, 3.0, 1.0])
    form = [[2.0 + 0.18 * math.cos(angle), 3.0 + 0.18 * math.sin(angle), 1.0] for angle in numpy.linspace(math.pi, 0.0, 25)]
    bridge.ok("wood_bend", name="rail", form=form)
    points = world("rail")
    assert abs(points[:, 2].mean() - 1.0) < 0.02 and 3.15 < points[:, 1].max() < 3.21 and 1.79 < points[:, 0].min() < 1.85


def leg_and_seat(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="seat", species="elm", cut="flat_sawn", start=[-0.2, 0.0, 0.45], end=[0.2, 0.0, 0.45], width=0.36, thickness=0.04, up=[0, 0, 1])
    bridge.ok("wood_stock", name="leg", species="ash", cut="riven", start=[3.0, 0.0, 0.0], end=[3.0, 0.0, 0.43], width=0.035, thickness=0.035)


def test_attach_puts_the_leg_end_on_the_seat_underside_splayed_and_raked(bridge):
    leg_and_seat(bridge)
    placed = bridge.ok("attach", name="leg", anchor="end", target="seat", target_anchor="underside-left-front", splay=12.0, rake=8.0)
    seat = world("seat")
    corner = Vector((seat[:, 0].min(), seat[:, 1].min(), seat[:, 2].min()))
    assert (Vector(placed["anchor"]) - corner).length < 1e-4 and (Vector(placed["target_point"]) - corner).length < 1e-4
    axis = Vector(placed["axis"])
    assert axis.z < 0 and axis.x < 0 and axis.y < 0
    assert abs(math.degrees(math.atan2(-axis.x, -axis.z)) - 12.0) < 1e-3 and abs(math.degrees(math.atan2(-axis.y, -axis.z)) - 8.0) < 1e-3
    assert placed["relation"] == "end>seat:underside-left-front" and "warnings" not in placed
    sunk = bridge.ok("attach", name="leg", anchor="end", target="seat", target_anchor="underside", depth=0.02)
    assert abs(sunk["anchor"][2] - (corner.z + 0.02)) < 1e-4


def test_attach_warns_when_a_part_overlaps_one_it_has_no_relation_to(bridge):
    leg_and_seat(bridge)
    bridge.ok("add_primitive", type="cube", name="crate", size=0.2, location=[0.0, 0.0, 0.3])
    placed = bridge.ok("attach", name="leg", anchor="end", target="seat", target_anchor="underside")
    assert [warning["at"] for warning in placed["warnings"]] == ["crate"] and placed["warnings"][0]["code"] == "constraint"


def test_attach_refuses_anchors_it_cannot_follow(bridge):
    leg_and_seat(bridge)
    detail = bridge.call("attach", name="leg", anchor="top", target="seat", target_anchor="underside", splay=5.0)["error"]["detail"]
    assert detail["code"] == "argument" and detail["at"] == "anchor"
    detail = bridge.call("attach", name="leg", anchor="end", target="seat", target_anchor="center", splay=5.0)["error"]["detail"]
    assert detail["code"] == "argument" and detail["at"] == "target_anchor"
    assert "unknown anchor word" in bridge.refuse("attach", "bad_args", name="leg", anchor="end-ish", target="seat")


def test_a_duplicated_post_and_leg_keep_their_joint_for_assembly(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="post", species="oak", cut="quarter_sawn", start=[0.0, 0.0, 0.3], end=[0.0, 0.0, 0.72], width=0.06, thickness=0.06)
    bridge.ok("wood_stock", name="foot", species="oak", cut="riven", start=[0.0, 0.0, 0.0], end=[0.0, 0.0, 0.3], width=0.05, thickness=0.05)
    bridge.ok("wood_turn", name="foot", profile="swelled", diameter=0.045, seed=1)
    bridge.ok("wood_joint", kind="round", host="post", member="foot", end="end", diameter=0.025, depth=0.03)
    assert bridge.ok("duplicate", name="post", new_name="post_2", offset=[0.6, 0.0, 0.0])["joints_carried"] == 1
    bridge.ok("duplicate", name="foot", new_name="foot_2", offset=[0.6, 0.0, 0.0])
    joints = bridge.ok("wood_assemble", name="pair", names=["post", "foot", "post_2", "foot_2"])["joints"]
    assert sorted((joint["host"], joint["member"]) for joint in joints) == [("post", "foot"), ("post_2", "foot_2")], joints


if __name__ == "__main__":
    run(globals())
