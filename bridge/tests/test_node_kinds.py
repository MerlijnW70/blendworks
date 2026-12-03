import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

TIMBER_AND_RUSH_KINDS = ("vector_rotate", "tangent", "uv_map", "object_info", "camera_data", "light_path", "bevel", "translucent_bsdf", "transparent_bsdf",
                         "volume_absorption")


def test_material_info_reads_the_nodes_timber_and_rush_materials_use_and_builds_them_again(bridge):
    bridge.ok("new_scene")
    nodes = [{"name": kind, "type": kind} for kind in TIMBER_AND_RUSH_KINDS] + [{"name": "Output", "type": "material_output"}]
    links = [{"from_node": "translucent_bsdf", "from_socket": "BSDF", "to_node": "Output", "to_socket": "Surface"},
             {"from_node": "volume_absorption", "from_socket": "Volume", "to_node": "Output", "to_socket": "Volume"},
             {"from_node": "uv_map", "from_socket": "UV", "to_node": "vector_rotate", "to_socket": "Vector"}]
    bridge.ok("material_nodes", name="Rush", nodes=nodes, links=links)
    first = bridge.ok("material_info", name="Rush")
    assert first["editable"] is True
    assert sorted(entry["type"] for entry in first["nodes"]) == sorted(TIMBER_AND_RUSH_KINDS + ("material_output",))
    bridge.ok("material_nodes", name="Copy", nodes=first["nodes"], links=first["links"])
    second = bridge.ok("material_info", name="Copy")
    assert second["nodes"] == first["nodes"] and second["links"] == first["links"]


if __name__ == "__main__":
    run(globals())
