from ...core.errors import bad_args
from ...core.graph_build import add_link, apply_input, apply_setting, apply_stops, check_acyclic, find_socket, make_node
from ...core.graph_catalog import BY_IDNAME, KINDS
from ...core.nodes import Graph


def updated(node, spec, where):
    kind_name = BY_IDNAME.get(node.bl_idname)
    if kind_name != spec["type"]:
        raise bad_args(f"{where}: the node {node.name} is a {kind_name or node.bl_idname}, not a {spec['type']}; give its own type or a new name")
    kind = KINDS[kind_name]
    if "stops" in spec and not kind.stops:
        raise bad_args(f"{where}: only a color_ramp has stops")
    for entry in spec.get("settings", []):
        apply_setting(node, kind, entry, where)
    seen = set()
    for entry in spec.get("inputs", []):
        apply_input(node, kind, entry, where, seen)
    if "stops" in spec:
        apply_stops(node, spec["stops"], where)


def node_named(names, name, where):
    node = names.get(name)
    if node is None:
        raise bad_args(f"{where}: the material has no node named {name}")
    return node


def cut_links(tree, node, socket_key, where):
    socket = find_socket(node.inputs, socket_key, f"{where}: {node.name}")
    for link in list(socket.links):
        tree.links.remove(link)


def edit_graph(tree, nodes, links, unlink, remove):
    names = {node.name: node for node in tree.nodes}
    for index, name in enumerate(remove):
        tree.nodes.remove(node_named(names, name, f"remove[{index}]"))
        del names[name]
    for index, entry in enumerate(unlink):
        cut_links(tree, node_named(names, entry["to_node"], f"unlink[{index}]"), entry["to_socket"], f"unlink[{index}]")
    for index, spec in enumerate(nodes):
        where = f"nodes[{index}] {spec['name']}"
        if spec["name"] in names:
            updated(names[spec["name"]], spec, where)
        else:
            make_node(tree, spec, names, where)
    for index, link in enumerate(links):
        cut_links(tree, node_named(names, link["to_node"], f"links[{index}]"), link["to_socket"], f"links[{index}]")
        add_link(tree, names, link, f"links[{index}]")
    check_acyclic([{"name": name} for name in names], [{"from_node": link.from_node.name, "to_node": link.to_node.name} for link in tree.links])
    outputs = [node for node in tree.nodes if node.bl_idname == KINDS["material_output"].idname]
    if len(outputs) != 1 or not outputs[0].inputs["Surface"].is_linked:
        raise bad_args("after the edit the material needs exactly one material_output with a shader linked into its Surface")
    Graph(tree).layout()
