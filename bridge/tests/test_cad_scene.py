import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from blendworks_bridge.core.handler import Context
from blendworks_bridge.packs.cad.cad_env import ENV_VARIABLE, default_env, installed
from blendworks_bridge.packs.cad.cad_look import dress
from blendworks_bridge.packs.cad.cad_scene import build_root, connections_of, part_objects, record_connections
from blendworks_bridge.packs.modelling.commands.attach import related_names
from blendworks_bridge.packs.products.wood_finish_adopt import is_wood
from blendworks_bridge.packs.products.wood_joinery_records import joints_of
from test_cad_check import box


def built(bridge, boxes, connections=(), colours=None):
    ctx = Context(bridge.handler, None)
    records, meshes = zip(*boxes)
    root = build_root(ctx, "piece", [0.0, 0.0, 0.0], {"parts": len(records)})
    objects = part_objects(ctx, root, list(records), list(meshes))
    ctx.view_layer.update()
    record_connections(objects, list(connections))
    look = dress(ctx, root, objects, list(records), colours or {})
    return ctx, objects, look


def stool(bridge, colours=None):
    boxes = [box([0, 0, 0.4], [0.4, 0.4, 0.42], "seat", "wood"), box([0, 0, 0], [0.03, 0.03, 0.4], "leg", "steel"),
             box([0.1, 0.1, 0.42], [0.3, 0.3, 0.47], "cushion", "fabric"), box([0.18, 0.18, 0.47], [0.22, 0.22, 0.48], "lens", "glass")]
    connections = [{"a": "leg", "b": "seat", "kind": "screw"}, {"a": "cushion", "b": "seat", "kind": "rest"}, {"a": "lens", "b": "cushion", "kind": "glue"}]
    return built(bridge, boxes, connections, colours)


def test_every_part_is_its_own_object_under_the_root(bridge):
    _, objects, _ = stool(bridge)
    root = bpy.data.objects["piece"]
    assert sorted(child.name for child in root.children) == ["piece_cushion", "piece_leg", "piece_lens", "piece_seat"]
    leg = objects["leg"]
    assert leg["part"] == "leg" and leg["cad_material"] == "steel" and len(leg.data.polygons) == 12
    assert numpy.allclose([tuple(leg.matrix_world @ vertex.co) for vertex in leg.data.vertices][7], [0.03, 0.03, 0.4], atol=1e-6)


def test_materials_map_to_blendworks_presets_and_wood_becomes_wood(bridge):
    _, objects, look = stool(bridge)
    assert is_wood(objects["seat"]) and look["wood"] == {"oak": 1}
    assert objects["leg"].data.materials[0].name == "piece_steel"
    assert objects["lens"].data.materials[0].name.startswith("glass_")
    principled = next(node for node in objects["leg"].data.materials[0].node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    assert principled.inputs["Metallic"].is_linked or principled.inputs["Metallic"].default_value > 0.5
    assert sorted(look["materials"]) == ["glass_piece_glass", "piece_fabric", "piece_steel"]


def test_a_colour_paints_steel_and_dyes_fabric(bridge):
    _, objects, look = stool(bridge, {"leg": [0.5, 0.02, 0.02], "cushion": [0.1, 0.3, 0.1]})
    assert objects["leg"].data.materials[0].name == "piece_steel_800505"
    assert "piece_fabric_1a4c1a" in look["materials"]


def test_connections_are_recorded_for_relations_and_the_assembly_check(bridge):
    _, objects, _ = stool(bridge)
    assert connections_of(objects["seat"]) == [{"kind": "screw", "other": "piece_leg"}, {"kind": "rest", "other": "piece_cushion"}]
    assert related_names(objects["seat"]) >= {"piece_leg", "piece_cushion"}
    joints = joints_of(list(objects.values()))
    assert sorted((joint["kind"], joint["host"], joint["member"]) for joint in joints) == [
        ("glue", "piece_lens", "piece_cushion"), ("rest", "piece_cushion", "piece_seat"), ("screw", "piece_leg", "piece_seat")]


def test_a_fabric_cushion_softens_into_settled_cloth_that_keeps_its_name_and_links(bridge):
    stool(bridge)
    result = bridge.ok("cad_soften", names=["piece_cushion"], fabric="cotton", spacing=0.02, seconds=4.0)
    cushion = bpy.data.objects["piece_cushion"]
    assert result["closed"] and result["settled"] and cushion.parent.name == "piece" and cushion["cad_soft"] == "cotton"
    assert connections_of(cushion) == [{"kind": "rest", "other": "piece_seat"}, {"kind": "glue", "other": "piece_lens"}]
    points = numpy.array([tuple(cushion.matrix_world @ vertex.co) for vertex in cushion.data.vertices])
    assert points[:, 2].min() > 0.415 and len(cushion.data.vertices) > 100 and cushion.data.materials[0].name == "piece_fabric"


def test_soften_refuses_rigid_parts_and_objects_outside_a_build(bridge):
    stool(bridge)
    assert "not a soft material" in bridge.refuse("cad_soften", "bad_args", names=["piece_leg"])
    bridge.ok("add_primitive", type="cube", name="loose", size=0.1)
    assert "not a part of a cad_build" in bridge.refuse("cad_soften", "bad_args", names=["loose"])


def test_a_build_without_the_cad_environment_names_the_setup_command(bridge):
    empty = tempfile.mkdtemp(prefix="blendworks-no-cad-")
    saved = os.environ.get(ENV_VARIABLE)
    os.environ[ENV_VARIABLE] = empty
    try:
        message = bridge.refuse("cad_build", "failed", name="probe", source="import cadquery as cq")
    finally:
        if saved is None:
            os.environ.pop(ENV_VARIABLE, None)
        else:
            os.environ[ENV_VARIABLE] = saved
    assert message.startswith("cad_environment") and "npm run cad:setup" in message and "probe" not in bpy.data.objects


def test_a_build_runs_the_code_where_the_cad_environment_is_installed_and_names_the_setup_where_it_is_not(bridge):
    source = "\n".join(["import cadquery as cq", "def parts():", "    return {'block': cq.Workplane().box(0.1, 0.1, 0.1).translate((0, 0, 0.05))}",
                        "def materials():", "    return {'block': 'stone'}"])
    if installed() is None:
        assert "npm run cad:setup" in bridge.refuse("cad_build", "failed", name="block", source=source)
        return
    result = bridge.ok("cad_build", name="block", source=source)
    assert result["check"]["plausible"] and bpy.data.objects["block_block"].parent.name == "block"


def test_the_bridge_looks_for_the_cad_environment_where_the_setup_puts_it(bridge):
    assert default_env({"LOCALAPPDATA": "C:/Users/ada/AppData/Local"}, "win32", "unused") == os.path.join("C:/Users/ada/AppData/Local", "blendworks", "cad-env")
    assert default_env({}, "linux", "/home/ada") == os.path.join("/home/ada", ".cache", "blendworks", "cad-env")
    assert default_env({"BLENDWORKS_SLOTS_DIR": "/elsewhere"}, "linux", "/home/ada") == os.path.join("/home/ada", ".cache", "blendworks", "cad-env")


if __name__ == "__main__":
    run(globals())
