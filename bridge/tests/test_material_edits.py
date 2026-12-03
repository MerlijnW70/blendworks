import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run
from texture_helpers import world_state

from blendworks_bridge.core.limits import MAX_GRAPH_NODES

def principled_name(info):
    return next(entry["name"] for entry in info["nodes"] if entry["type"] == "principled_bsdf")


def large_graph(bridge, name, count):
    nodes = [{"name": "Out", "type": "material_output"}, {"name": "Shader", "type": "principled_bsdf"}]
    nodes += [{"name": f"Step{index}", "type": "math", "settings": [{"name": "operation", "text": "ADD"}]} for index in range(count)]
    links = [{"from_node": "Shader", "from_socket": "BSDF", "to_node": "Out", "to_socket": "Surface"}]
    links += [{"from_node": f"Step{index}", "from_socket": "Value", "to_node": f"Step{index + 1}", "to_socket": "Value"} for index in range(count - 1)]
    links.append({"from_node": f"Step{count - 1}", "from_socket": "Value", "to_node": "Shader", "to_socket": "Roughness"})
    bridge.ok("material_nodes", name=name, nodes=nodes, links=links)
    more = [{"name": f"More{index}", "type": "value", "inputs": [{"socket": "Value", "number": 0.1}]} for index in range(count)]
    bridge.ok("material_nodes", name=name, edit=True, nodes=more)
    return name


def test_a_graph_larger_than_one_call_is_edited_in_place(bridge):
    name = large_graph(bridge, "Big", MAX_GRAPH_NODES - 2)
    tree = bpy.data.materials[name].node_tree
    before = len(tree.nodes)
    assert before > MAX_GRAPH_NODES, before
    shader = principled_name(bridge.ok("material_info", name=name))
    result = bridge.ok("material_nodes", name=name, edit=True, unlink=[{"to_node": shader, "to_socket": "Roughness"}],
                       nodes=[{"name": shader, "type": "principled_bsdf", "inputs": [{"socket": "Roughness", "number": 0.8}]},
                              {"name": "Sheen", "type": "value", "inputs": [{"socket": "Value", "number": 0.3}]}],
                       links=[{"from_node": "Sheen", "from_socket": "Value", "to_node": shader, "to_socket": "Coat Weight"}])
    roughness = tree.nodes[shader].inputs["Roughness"]
    assert not roughness.is_linked and abs(roughness.default_value - 0.8) < 1e-6
    assert tree.nodes[shader].inputs["Coat Weight"].links[0].from_node.name == "Sheen"
    assert result["nodes"] == before + 1 and result["created"] is False


def test_edits_that_break_the_graph_are_refused_and_change_nothing(bridge):
    name = large_graph(bridge, "Big", 10)
    output = next(entry["name"] for entry in bridge.ok("material_info", name=name)["nodes"] if entry["type"] == "material_output")
    before = world_state()
    assert "material_output" in bridge.refuse("material_nodes", "bad_args", name=name, edit=True, drop=[output])
    assert "not a value" in bridge.refuse("material_nodes", "bad_args", name=name, edit=True, nodes=[{"name": output, "type": "value"}])
    assert "no material" in bridge.refuse("material_nodes", "bad_args", name="Missing", edit=True, nodes=[{"name": "V", "type": "value"}])
    assert "edit true" in bridge.refuse("material_nodes", "bad_args", name=name, drop=[output])
    assert world_state() == before


def layered_steel(bridge):
    bridge.ok("material_procedural", name="Steel", worn_metal={})
    bridge.ok("material_layer", material="Steel", rust={}, mask="edges")
    return bridge.ok("material_layer", material="Steel", mask="noise", amount=0.3, dirt={})


def test_a_layer_is_removed_or_replaced_and_the_rest_kept(bridge):
    bridge.ok("add_primitive", type="cube", name="Box")
    assert [entry["preset"] for entry in layered_steel(bridge)["layers"]] == ["rust", "dirt"]
    bridge.ok("assign_material", name="Box", material="Steel")
    bridge.ok("material_procedural", name="Plain", worn_metal={})
    bridge.ok("material_layer", material="Plain", mask="noise", amount=0.3, dirt={})
    removed = bridge.ok("material_layer", material="Steel", drop=1)
    assert [entry["preset"] for entry in removed["layers"]] == ["dirt"]
    assert removed["nodes"] == len(bpy.data.materials["Plain"].node_tree.nodes)
    assert bpy.data.objects["Box"].active_material.name == "Steel"
    replaced = bridge.ok("material_layer", material="Steel", replace=1, mask="up_facing", concrete={})
    assert [entry["preset"] for entry in replaced["layers"]] == ["concrete"]
    assert bpy.data.objects["Box"].active_material == bpy.data.materials["Steel"]


def test_layers_are_not_taken_apart_after_another_tool_changed_the_material(bridge):
    layered_steel(bridge)
    assert "1 to 2" in bridge.refuse("material_layer", "bad_args", material="Steel", drop=3)
    shader = principled_name(bridge.ok("material_info", name="Steel"))
    bridge.ok("material_nodes", name="Steel", edit=True, nodes=[{"name": "Extra", "type": "value"}])
    assert "changed by another tool" in bridge.refuse("material_layer", "bad_args", material="Steel", drop=1)
    assert shader in bpy.data.materials["Steel"].node_tree.nodes


if __name__ == "__main__":
    run(globals())
