import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run
from blendworks_bridge.packs.cad.cad_env import installed

STONE = ["def materials():", "    return {'block': 'stone'}"]


def block_source(size):
    return "\n".join(["import cadquery as cq", "def parts():", f"    return {{'block': cq.Workplane().box({size}, {size}, {size}).translate((0, 0, {size / 2}))}}"] + STONE)


def test_building_again_under_the_same_name_replaces_the_build_and_keeps_other_objects(bridge):
    if installed() is None:
        return
    bridge.ok("add_primitive", type="cube", name="neighbour", size=0.1, location=[1.0, 0.0, 0.05])
    bridge.ok("cad_build", name="crate", source=block_source(0.1))
    again = bridge.ok("cad_build", name="crate", source=block_source(0.2))
    assert again["name"] == "crate" and "neighbour" in bpy.data.objects
    assert sorted(child.name for child in bpy.data.objects["crate"].children) == ["crate_block"]
    assert abs(bpy.data.objects["crate_block"].dimensions.x - 0.2) < 1e-4


def written_record(bridge, file, kind, result):
    folder = os.path.join(bridge.workspace, "measure")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, file), "w", encoding="utf-8") as handle:
        json.dump({"format": "blendworks-measure-1", "kind": kind, "result": result, "views": []}, handle)
    return f"measure/{file}"


def width_probe(name):
    return "\n".join(["import cadquery as cq", "def parts():", f"    data = measured.data({name!r})", "    assert 'result' not in data and data['kind'] in ('outline', 'sawn')",
                      "    points = data['outline'] if data['kind'] == 'outline' else data['extrude_outline']['outline']",
                      "    return {'block': cq.Workplane().box(2 * max(x for x, _ in points), 0.1, 0.1).translate((0, 0, 0.05))}"] + STONE)


def reading(expression):
    return "\n".join(["import cadquery as cq", "def parts():", f"    return {{'block': {expression}}}"] + STONE)


def test_measured_data_has_one_shape_for_every_kind_and_refuses_what_is_missing(bridge):
    if installed() is None:
        return
    square = [[-0.1, 0.0], [0.1, 0.0], [0.1, 0.2], [-0.1, 0.2]]
    measurements = [{"name": "front", "record": written_record(bridge, "front.json", "outline", {"kind": "outline", "outline": square, "stations": [[0.0, -0.1, 0.1]]})},
                    {"name": "plank", "record": written_record(bridge, "plank.json", "sawn", {"kind": "sawn", "extrude_outline": {"outline": square}})}]
    for name in ("front", "plank"):
        bridge.ok("cad_build", name=f"shape_{name}", source=width_probe(name), measurements=measurements)
        assert abs(bpy.data.objects[f"shape_{name}_block"].dimensions.x - 0.2) < 1e-4
    missing_field = bridge.refuse("cad_build", "bad_args", name="probe", measurements=measurements, source=reading("measured.data('plank')['outline']"))
    assert "cad_measurement" in missing_field and "sawn measurement and holds no 'outline'" in missing_field and "extrude_outline" in missing_field
    missing_view = bridge.refuse("cad_build", "bad_args", name="probe", measurements=measurements, source=reading("measured.data('side')"))
    assert "no measurement named 'side'" in missing_view and "front, plank" in missing_view


def test_mesh_overlaps_the_exact_solids_do_not_have_are_dismissed_and_the_mass_is_broken_down(bridge):
    if installed() is None:
        return
    source = "\n".join(["import cadquery as cq", "def parts():", "    return {'tube': cq.Workplane().circle(0.05).circle(0.03).extrude(1.0), 'rod': cq.Workplane().circle(0.03).extrude(1.5).rotate((0, 0, 0), (0, 0, 1), 3.5)}",
                         "def materials():", "    return {'tube': 'aluminium', 'rod': 'steel'}"])
    fitted = bridge.ok("cad_build", name="sleeve", source=source, tolerance=0.005, mass_kg=[1.0, 5.0])
    check = fitted["check"]
    assert check["plausible"] and not [entry for entry in check["findings"] if entry["code"] == "overlap"], check["findings"]
    dismissed = check["overlaps_dismissed"]["pairs"]
    assert dismissed and dismissed[0]["parts"] == ["rod", "tube"] and dismissed[0]["mesh_mm3"] > 50.0 and dismissed[0]["mm3"] < 1.0, dismissed
    assert [entry["part"] for entry in check["heaviest"]] == ["rod", "tube"] and abs(check["heaviest"][0]["kg"] - 33.3) < 0.4, check["heaviest"]
    warning = next(entry for entry in check["warnings"] if entry["code"] == "mass_outside_range")
    assert warning["range_kg"] == [1.0, 5.0] and abs(warning["mass_kg"] - check["mass_kg"]) < 1e-6
    sunk = source.replace("cq.Workplane().circle(0.03).extrude(1.5)", "cq.Workplane().circle(0.035).extrude(1.5)")
    pressed = bridge.ok("cad_build", name="sleeve", source=sunk, tolerance=0.005, mass_kg=[20.0, 60.0])
    assert [entry["code"] for entry in pressed["check"]["findings"]] == ["overlap"] and pressed["check"]["findings"][0]["mm3"] > 1000.0
    assert not [entry for entry in pressed["check"]["warnings"] if entry["code"] == "mass_outside_range"]


if __name__ == "__main__":
    run(globals())
