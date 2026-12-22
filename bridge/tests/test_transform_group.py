import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import close, run


def test_single_name_backwards_compatible(bridge):
    bridge.ok("add_primitive", type="cube", name="Solo", location=[1.0, 2.0, 3.0])
    res = bridge.ok("transform", name="Solo", location=[4.0, 5.0, 6.0], rotation=[10.0, 20.0, 30.0], scale=[2.0, 3.0, 4.0])
    assert set(res.keys()) == {"name", "location", "rotation", "scale"}
    assert res["name"] == "Solo"
    close(res["location"], [4.0, 5.0, 6.0])
    close(res["rotation"], [10.0, 20.0, 30.0])
    close(res["scale"], [2.0, 3.0, 4.0])

    rel = bridge.ok("transform", name="Solo", location=[1.0, -1.0, 0.5], rotation=[5.0, 0.0, -10.0], scale=[0.5, 2.0, 1.0], relative=True)
    assert set(rel.keys()) == {"name", "location", "rotation", "scale"}
    close(rel["location"], [5.0, 4.0, 6.5])
    close(rel["rotation"], [15.0, 20.0, 20.0])
    close(rel["scale"], [1.0, 6.0, 4.0])


def test_group_absolute_and_relative_transforms(bridge):
    bridge.ok("add_primitive", type="cube", name="A", location=[1.0, 0.0, 0.0])
    bridge.ok("add_primitive", type="cube", name="B", location=[2.0, 3.0, 4.0])

    abs_res = bridge.ok("transform", names=["A", "B"], location=[5.0, 6.0, 7.0], rotation=[15.0, 30.0, 45.0], scale=[2.0, 0.5, 3.0])
    assert set(abs_res.keys()) == {"name", "transformed", "location", "rotation", "scale"}
    assert abs_res["name"] == "A"
    assert abs_res["transformed"] == ["A", "B"]
    close(abs_res["location"], [5.0, 6.0, 7.0])
    close(abs_res["rotation"], [15.0, 30.0, 45.0])
    close(abs_res["scale"], [2.0, 0.5, 3.0])
    for obj_name in ("A", "B"):
        info = bridge.info(obj_name)
        close(info["location"], [5.0, 6.0, 7.0])
        close(info["rotation"], [15.0, 30.0, 45.0])
        close(info["scale"], [2.0, 0.5, 3.0])

    bridge.ok("transform", name="B", location=[10.0, 0.0, -2.0], rotation=[0.0, 10.0, 0.0], scale=[1.0, 4.0, 2.0])
    rel_res = bridge.ok("transform", names=["A", "B"], location=[1.0, -2.0, 3.0], rotation=[5.0, 10.0, -15.0], scale=[0.5, 2.0, 1.0], relative=True)
    assert rel_res["name"] == "A"
    assert rel_res["transformed"] == ["A", "B"]
    close(rel_res["location"], [6.0, 4.0, 10.0])
    close(rel_res["rotation"], [20.0, 40.0, 30.0])
    close(rel_res["scale"], [1.0, 1.0, 3.0])
    b_info = bridge.info("B")
    close(b_info["location"], [11.0, -2.0, 1.0])
    close(b_info["rotation"], [5.0, 20.0, -15.0])
    close(b_info["scale"], [0.5, 8.0, 2.0])


def test_duplicate_names_deduplicated_for_relative_transform(bridge):
    bridge.ok("add_primitive", type="cube", name="A", location=[1.0, 2.0, 3.0])
    bridge.ok("add_primitive", type="cube", name="B", location=[4.0, 5.0, 6.0])

    res = bridge.ok("transform", name="A", names=["B", "A", "B"], location=[2.0, 0.0, -1.0], rotation=[0.0, 0.0, 30.0], scale=[2.0, 2.0, 2.0], relative=True)
    assert res["name"] == "A"
    assert res["transformed"] == ["A", "B"]
    close(res["location"], [3.0, 2.0, 2.0])
    close(res["rotation"], [0.0, 0.0, 30.0])
    close(res["scale"], [2.0, 2.0, 2.0])
    b_info = bridge.info("B")
    close(b_info["location"], [6.0, 5.0, 5.0])
    close(b_info["rotation"], [0.0, 0.0, 30.0])
    close(b_info["scale"], [2.0, 2.0, 2.0])


def test_parent_child_and_grandchild_not_double_transformed(bridge):
    bridge.ok("add_primitive", type="cube", name="Parent", location=[1.0, 0.0, 0.0])
    bridge.ok("add_primitive", type="cube", name="Child", location=[1.0, 2.0, 0.0])
    bridge.ok("add_primitive", type="cube", name="Grandchild", location=[1.0, 2.0, 3.0])
    bridge.ok("parent", name="Child", parent="Parent")
    bridge.ok("parent", name="Grandchild", parent="Child")

    res = bridge.ok("transform", names=["Parent", "Child"], location=[3.0, 0.0, 0.0], relative=True)
    assert res["name"] == "Parent"
    assert res["transformed"] == ["Parent"]
    bpy.context.view_layer.update()
    close(list(bpy.data.objects["Parent"].matrix_world.translation), [4.0, 0.0, 0.0])
    close(list(bpy.data.objects["Child"].matrix_world.translation), [4.0, 2.0, 0.0])
    close(list(bpy.data.objects["Grandchild"].matrix_world.translation), [4.0, 2.0, 3.0])

    res2 = bridge.ok("transform", names=["Grandchild", "Parent"], location=[0.0, 1.0, 0.0], relative=True)
    assert res2["name"] == "Grandchild"
    assert res2["transformed"] == ["Parent"]
    bpy.context.view_layer.update()
    close(list(bpy.data.objects["Parent"].matrix_world.translation), [4.0, 1.0, 0.0])
    close(list(bpy.data.objects["Child"].matrix_world.translation), [4.0, 3.0, 0.0])
    close(list(bpy.data.objects["Grandchild"].matrix_world.translation), [4.0, 3.0, 3.0])


def test_transform_group_error_cases(bridge):
    bridge.ok("add_primitive", type="cube", name="A", location=[1.0, 2.0, 3.0])

    bridge.refuse("transform", "bad_args", location=[1.0, 0.0, 0.0])
    bridge.refuse("transform", "bad_args", names=[], location=[1.0, 0.0, 0.0])
    bridge.refuse("transform", "bad_args", name="A")
    bridge.refuse("transform", "bad_args", names=["A"])
    bridge.refuse("transform", "bad_args", names=["A"], scale=[0.0, 1.0, 1.0])
    bridge.refuse("transform", "bad_args", names=["A"], scale=[1.0, 0.0, 1.0])
    bridge.refuse("transform", "bad_args", names=["A"], scale=[1.0, 1.0, 0.0])
    bridge.refuse("transform", "not_found", names=["A", "Missing"], location=[9.0, 9.0, 9.0])
    close(bridge.info("A")["location"], [1.0, 2.0, 3.0])


run(globals())
