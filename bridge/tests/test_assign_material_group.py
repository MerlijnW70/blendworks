import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run


def _add_data_object(name, kind):
    data = bpy.data.curves.new(f"{name}Data", kind)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return obj


def test_single_name_backwards_compatible(bridge):
    bridge.ok("add_primitive", type="cube", name="Solo")
    bridge.ok("add_material", name="Wood")
    bridge.ok("add_material", name="Metal")

    whole = bridge.ok("assign_material", name="Solo", material="Wood")
    assert whole == {"name": "Solo", "material": "Wood", "faces": 6}
    assert bridge.info("Solo")["materials"] == ["Wood"]

    partial = bridge.ok("assign_material", name="Solo", material="Metal", facing="up")
    assert partial == {"name": "Solo", "material": "Metal", "slot": 1, "faces": 1}
    assert bridge.info("Solo")["materials"] == ["Wood", "Metal"]
    mesh = bpy.data.objects["Solo"].data
    assert sorted(polygon.material_index for polygon in mesh.polygons) == [0, 0, 0, 0, 0, 1]

    by_index = bridge.ok("assign_material", name="Solo", material="Metal", faces=[0, 1])
    assert by_index == {"name": "Solo", "material": "Metal", "slot": 1, "faces": 2}
    assert bridge.info("Solo")["materials"] == ["Wood", "Metal"]

    reset = bridge.ok("assign_material", name="Solo", material="Wood")
    assert reset == {"name": "Solo", "material": "Wood", "faces": 6}
    assert all(polygon.material_index == 0 for polygon in mesh.polygons)
    assert bridge.info("Solo")["materials"] == ["Wood"]


def test_multi_object_names_assignment_including_curve_and_font(bridge):
    bridge.ok("add_primitive", type="cube", name="BoxA")
    bridge.ok("add_primitive", type="plane", name="SheetB")
    curve = _add_data_object("CurveC", "CURVE")
    font = _add_data_object("FontD", "FONT")
    bridge.ok("add_material", name="Oak")
    bridge.ok("add_material", name="Brass")

    bridge.ok("assign_material", name="BoxA", material="Brass")
    res = bridge.ok("assign_material", names=["BoxA", "SheetB", "CurveC", "FontD"], material="Oak")
    assert res == {
        "name": "BoxA",
        "assigned": ["BoxA", "SheetB", "CurveC", "FontD"],
        "material": "Oak",
        "faces": 7,
    }
    assert bridge.info("BoxA")["materials"] == ["Oak"]
    assert bridge.info("SheetB")["materials"] == ["Oak"]
    assert [m.name for m in curve.data.materials] == ["Oak"]
    assert [m.name for m in font.data.materials] == ["Oak"]
    assert all(polygon.material_index == 0 for polygon in bpy.data.objects["BoxA"].data.polygons)
    assert all(polygon.material_index == 0 for polygon in bpy.data.objects["SheetB"].data.polygons)


def test_duplicate_names_deduplicated_preserving_order(bridge):
    bridge.ok("add_primitive", type="cube", name="A")
    bridge.ok("add_primitive", type="plane", name="B")
    bridge.ok("add_material", name="Clay")

    res = bridge.ok("assign_material", name="A", names=["B", "A", "B"], material="Clay")
    assert res == {
        "name": "A",
        "assigned": ["A", "B"],
        "material": "Clay",
        "faces": 7,
    }
    assert bridge.info("A")["materials"] == ["Clay"]
    assert bridge.info("B")["materials"] == ["Clay"]

    res2 = bridge.ok("assign_material", names=["B", "A", "B"], material="Clay")
    assert res2 == {
        "name": "B",
        "assigned": ["B", "A"],
        "material": "Clay",
        "faces": 7,
    }


def test_partial_facing_and_faces_across_multiple_meshes(bridge):
    bridge.ok("add_primitive", type="cube", name="CubeA")
    bridge.ok("add_primitive", type="cube", name="CubeB")
    bridge.ok("add_material", name="Base")
    bridge.ok("add_material", name="TopCoat")
    bridge.ok("add_material", name="Accent")

    bridge.ok("assign_material", names=["CubeA", "CubeB"], material="Base")
    res = bridge.ok("assign_material", names=["CubeA", "CubeB"], material="TopCoat", facing="up")
    assert res == {
        "name": "CubeA",
        "assigned": ["CubeA", "CubeB"],
        "material": "TopCoat",
        "faces": 2,
    }
    for obj_name in ("CubeA", "CubeB"):
        assert bridge.info(obj_name)["materials"] == ["Base", "TopCoat"]
        mesh = bpy.data.objects[obj_name].data
        assert sorted(polygon.material_index for polygon in mesh.polygons) == [0, 0, 0, 0, 0, 1]

    res2 = bridge.ok("assign_material", names=["CubeA", "CubeB"], material="Accent", faces=[0, 1])
    assert res2 == {
        "name": "CubeA",
        "assigned": ["CubeA", "CubeB"],
        "material": "Accent",
        "faces": 4,
    }
    for obj_name in ("CubeA", "CubeB"):
        assert bridge.info(obj_name)["materials"] == ["Base", "TopCoat", "Accent"]
        mesh = bpy.data.objects[obj_name].data
        assert sum(1 for polygon in mesh.polygons if polygon.material_index == 2) == 2


def test_error_cases_and_atomic_validation(bridge):
    bridge.ok("add_primitive", type="cube", name="MeshA")
    _add_data_object("CurveB", "CURVE")
    bridge.ok("add_light", type="point", name="Lamp")
    bridge.ok("add_camera", name="Cam", location=[0.0, -3.0, 1.0], target=[0.0, 0.0, 0.0])
    bridge.ok("add_material", name="Initial")
    bridge.ok("add_material", name="Gold")
    bridge.ok("assign_material", name="MeshA", material="Initial")

    bridge.refuse("assign_material", "bad_args", material="Gold")
    bridge.refuse("assign_material", "bad_args", names=[], material="Gold")
    bridge.refuse("assign_material", "not_found", names=["MeshA"], material="MissingMat")
    bridge.refuse("assign_material", "not_found", names=["MeshA", "NoSuchObj"], material="Gold")
    bridge.refuse("assign_material", "bad_args", names=["MeshA", "Lamp"], material="Gold")
    bridge.refuse("assign_material", "bad_args", names=["MeshA", "Cam"], material="Gold")
    bridge.refuse("assign_material", "bad_args", names=["MeshA", "CurveB"], material="Gold", facing="up")
    bridge.refuse("assign_material", "bad_args", names=["MeshA", "CurveB"], material="Gold", faces=[0])

    assert bridge.info("MeshA")["materials"] == ["Initial"]


run(globals())
