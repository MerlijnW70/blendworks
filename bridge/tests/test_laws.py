import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.packs.modelling.laws import CARDS, LAW_NAMES, POINTS, SOLID, SURFACE, broken_laws, inferred_form
from blendworks_bridge.packs.modelling.mesh_laws import laws_native, laws_python, mesh_arrays, native

CUBE = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]]
CUBE_FACES = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
SOUND = {"vertices": 8, "edges": 18, "triangles": 12, "euler": 2, "open_edges": 0, "overshared_edges": 0, "flipped_edges": 0, "degenerate_faces": 0,
         "nonfinite": 0, "bad_faces": 0, "volume": 1.0, "components": 1, "least_area": 1.0, "faces": 6}
BREAKS = {
    "finite": {"nonfinite": 1},
    "valid_faces": {"bad_faces": 2},
    "non_degenerate": {"degenerate_faces": 3},
    "manifold": {"overshared_edges": 1},
    "closed": {"open_edges": 4},
    "oriented": {"flipped_edges": 2},
    "euler": {"euler": 1},
    "positive_volume": {"volume": -1.0},
}


def topology_detail(bridge, cmd, **args):
    reply = bridge.call(cmd, **args)
    assert not reply["ok"], reply
    detail = reply["error"]["detail"]
    assert detail["code"] == "topology", detail
    return detail


def test_every_law_has_a_breaking_report_and_a_rule(bridge):
    assert set(BREAKS) == set(LAW_NAMES)
    for law, change in BREAKS.items():
        assert broken_laws(dict(SOUND, **change), SOLID) == [law], law
    assert broken_laws(SOUND, SOLID) == []


def test_forms_check_only_what_they_claim(bridge):
    assert broken_laws(dict(SOUND, open_edges=4), SURFACE) == []
    assert broken_laws(dict(SOUND, overshared_edges=1), SURFACE) == ["manifold"]
    assert broken_laws(dict(SOUND, overshared_edges=1), CARDS) == []
    assert broken_laws(dict(SOUND, degenerate_faces=2), POINTS) == []
    assert inferred_form(dict(SOUND, faces=0)) == POINTS
    assert inferred_form(dict(SOUND, open_edges=4)) == SURFACE
    assert inferred_form(dict(SOUND, overshared_edges=1)) == CARDS


def test_a_law_held_before_must_hold_after_and_old_faults_do_not_block(bridge):
    before = {"report": dict(SOUND, degenerate_faces=2), "form": SOLID}
    assert broken_laws(dict(SOUND, degenerate_faces=2), SOLID, before) == []
    assert broken_laws(dict(SOUND, degenerate_faces=3), SOLID, before) == ["non_degenerate"]


def test_native_and_python_laws_agree(bridge):
    bridge.ok("mesh_from_data", name="Box", vertices=CUBE, faces=CUBE_FACES)
    bridge.ok("add_primitive", type="torus", name="Ring")
    bridge.ok("add_primitive", type="plane", name="Sheet")
    core = native()
    for name in ("Box", "Ring", "Sheet"):
        arrays = mesh_arrays(bpy.data.objects[name].data)
        reference = laws_python(*arrays)
        if core is not None:
            fast = laws_native(core, *arrays)
            assert {k: v for k, v in fast.items() if k != "volume"} == {k: v for k, v in reference.items() if k != "volume"}, name
            assert abs(fast["volume"] - reference["volume"]) < 1e-9
    ring = laws_python(*mesh_arrays(bpy.data.objects["Ring"].data))
    assert (ring["euler"], ring["components"], ring["open_edges"]) == (0, 1, 0)
    sheet = laws_python(*mesh_arrays(bpy.data.objects["Sheet"].data))
    assert (sheet["open_edges"], sheet["euler"]) == (4, 1)


def test_a_new_part_with_zero_area_faces_is_kept_with_a_warning_in_its_receipt(bridge):
    reply = bridge.call("mesh_from_data", name="Sliver", vertices=[[0, 0, 0], [1, 0, 0], [2, 0, 0], [0, 1, 0]], faces=[[0, 1, 2], [0, 1, 3]])
    assert reply["ok"], reply
    warning = reply["receipt"]["laws"][0]
    assert warning["code"] == "topology" and warning["at"] == "Sliver" and warning["got"] == {"non_degenerate": 1}
    assert "area" in warning["required"]["non_degenerate"] and warning["hint"]


def test_a_declared_form_refuses_zero_area_faces_and_rolls_back(bridge):
    detail = topology_detail(bridge, "mesh_from_data", name="Sliver", vertices=[[0, 0, 0], [1, 0, 0], [2, 0, 0], [0, 1, 0]], faces=[[0, 1, 2], [0, 1, 3]], form="surface")
    assert detail["at"] == "Sliver" and detail["got"] == {"non_degenerate": 1}
    assert "area" in detail["required"]["non_degenerate"] and detail["hint"]
    assert "Sliver" not in bpy.data.objects


def test_a_declared_solid_must_be_closed(bridge):
    detail = topology_detail(bridge, "mesh_from_data", name="OpenBox", vertices=CUBE, faces=CUBE_FACES[1:], form="solid")
    assert detail["got"]["closed"] == 4 and detail["got"]["euler"] == 1
    bridge.ok("mesh_from_data", name="OpenBox", vertices=CUBE, faces=CUBE_FACES[1:], form="surface")


def test_an_inside_out_solid_is_refused(bridge):
    flipped = [list(reversed(face)) for face in CUBE_FACES]
    detail = topology_detail(bridge, "mesh_from_data", name="Inside", vertices=CUBE, faces=flipped, form="solid")
    assert detail["got"] == {"positive_volume": 1}


def test_a_declared_surface_must_stay_manifold(bridge):
    vertices = [[0, 0, 0], [1, 0, 0], [0.5, 1, 0], [0.5, -1, 0], [0.5, 0, 1]]
    detail = topology_detail(bridge, "mesh_from_data", name="Fin", vertices=vertices, faces=[[0, 1, 2], [1, 0, 3], [0, 1, 4]], form="surface")
    assert detail["got"] == {"manifold": 1}
    bridge.ok("mesh_from_data", name="Fin", vertices=vertices, faces=[[0, 1, 2], [1, 0, 3], [0, 1, 4]])


def test_an_edit_that_flattens_a_solid_is_rolled_back_unchanged(bridge):
    bridge.ok("mesh_from_data", name="Block", vertices=CUBE, faces=CUBE_FACES)
    before = bridge.ok("scene_info")["fingerprint"]
    detail = topology_detail(bridge, "transform_selection", name="Block", vertices=[4, 5, 6, 7], move=[0.0, 0.0, -1.0])
    assert detail["at"] == "Block" and detail["got"] == {"positive_volume": 1}
    assert bridge.ok("scene_info")["fingerprint"] == before
    assert max(vertex.co.z for vertex in bpy.data.objects["Block"].data.vertices) == 1.0


if __name__ == "__main__":
    run(globals())
