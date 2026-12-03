"""The material_procedural and material_layer commands: procedural presets and masked layers."""

import bpy

from ..timber import viewport as timber_viewport
from ....core.errors import bad_args, not_found
from ....core.nodes import Graph
from ....core.limits import FEWEST_MASK_PATCHES, FRACTION, MAX_LENGTH, MAX_SEED, SHORTEST_RAY_REACH, TEXTURE_FREQUENCY
from ..masks import GEOMETRIC, MASK_HELP, MASK_PARAMS, check_geometric_args, combined, geometric_mask, geometric_schema, mask_kinds
from ..occlusion import occlusion_mask
from ..pbr import users_of
from ..limits_layers import MATERIAL_LAYERS
from ..presets import PRESETS
from .. import layer_stack
from ..procedural import chosen_preset, displacement_of, preset_vector, surface_principled, wire_channels
from ....core.registry import command
from ....core.schema import REPLACES, boolean, integer, number, ref, string

BLENDED_INPUTS = (("Base Color", "base_color", "RGBA"), ("Roughness", "roughness", "FLOAT"), ("Metallic", "metallic", "FLOAT"))
MASKS = tuple(MASK_PARAMS)


def ensure_material(name):
    material = bpy.data.materials.get(name)
    created = material is None
    if created:
        material = bpy.data.materials.new(name)
        material.use_fake_user = True
    material.use_nodes = True
    return material, created


def preset_properties():
    return {name: preset.schema() for name, preset in PRESETS.items()}


@command(
    "material_procedural",
    "Create or rebuild a bakeable procedural material from one preset: wood, stone, marble, bark, brass, rust and more natural looks, or glass, ceramic, plastic, paint, metal, leather, rubber, paper.",
    dict({"name": ref(string("Material name; created, or rebuilt when it exists."), "material", REPLACES)}, **preset_properties()),
    ["name"],
    family="materials",
    intents=("realistic wood, worn metal, brass, rust, stone, marble, concrete, fabric or dirt", "aged or scratched preset material",
             "glass, glazed ceramic, glossy plastic, car paint, chrome or brushed aluminium from measured optics"),
    nearest=(("add_material", "for a plain colour"), ("material_layer", "to add wear on an existing material")),
)
def material_procedural(ctx, args):
    preset, params = chosen_preset(PRESETS, args)
    material, created = ensure_material(args["name"])
    tree = material.node_tree
    tree.nodes.clear()
    graph = Graph(tree)
    output = graph.node("ShaderNodeOutputMaterial", is_active_output=True)
    shader = graph.node("ShaderNodeBsdfPrincipled")
    graph.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    built, notes = preset.prepared(ctx, params)
    channels = preset.build(graph, built)
    wire_channels(graph, material, output, shader, channels, params["bump"])
    material.diffuse_color = viewport_color(params)
    graph.layout()
    return dict({"name": material.name, "created": created, "preset": preset.name, "params": params, "nodes": len(tree.nodes)}, **notes)


def viewport_color(params):
    if "species" in params and "finish" in params:
        return timber_viewport(params)
    for key in ("color", "light_color", "metal_color"):
        if key in params:
            return list(params[key][:3]) + [1.0]
    return [0.8, 0.8, 0.8, 1.0]


@command(
    "material_layer",
    "Blend a procedural preset over a material through a mask: noise, edges, cavity, a vertex colour, slope, height, up-facing or a named attribute; masks combine.",
    dict(
        {
            "material": ref(string("Material to layer onto; it needs a Principled BSDF feeding its output."), "material"),
            "mask": string(MASK_HELP, list(MASKS), "noise"),
            "amount": number("Share of the surface the overlay covers, 0 to 1, for the noise, edges, cavity and vertex_color masks (slope, height, up_facing and attribute set their own edges).", 0.0, FRACTION, 0.5),
            "softness": number("Softness of the mask's border, 0 to 1.", 0.0, FRACTION, 0.3),
            "mask_scale": number("Patches per metre of the noise mask and of the breakup noise.", FEWEST_MASK_PATCHES, TEXTURE_FREQUENCY, 8.0),
            "edge_source": string("Edge detection: ao (ambient occlusion from inside, works on low poly) or pointiness (vertex curvature).", ["ao", "pointiness"], "ao"),
            "distance": number("Reach in metres of the edge and cavity occlusion rays.", SHORTEST_RAY_REACH, MAX_LENGTH, 0.03),
            "layer": string("Colour attribute for the vertex_color mask; its brightness is the mask."),
            "invert": boolean("Invert the mask.", False),
            "breakup": number("Break the edges, cavity or vertex colour mask up with noise, 0 to 1.", 0.0, FRACTION, 0.5),
            "seed": integer("Seed of the mask noise.", 0, MAX_SEED, 0),
            "drop": integer("Take out this layer (1 is the first material_layer call on the material) and keep the others; the result lists the layers.", 1, MATERIAL_LAYERS),
            "replace": integer("Put this layer in place of the given layer, keeping the ones before and after it.", 1, MATERIAL_LAYERS),
            **geometric_schema(),
        },
        **preset_properties(),
    ),
    ["material"],
    family="materials",
    intents=("take a wear layer back out or swap it for another", "add rust, dirt or patina on top of a material", "wear on edges or in cavities", "moss or snow on up-facing surfaces", "a layer by slope angle, height or terrain attribute"),
    nearest=(("material_procedural", "for the base material"),),
)
def material_layer(ctx, args):
    material = bpy.data.materials.get(args["material"])
    if material is None:
        raise not_found(f"no material named {args['material']}")
    if "drop" in args and "replace" in args:
        raise bad_args("give drop or replace, not both")
    if "drop" in args or "replace" in args:
        action = "drop" if "drop" in args else "replace"
        stack, base = layer_stack.editable_stack(material, args[action], action)
        if action == "drop":
            stack = [entry["args"] for index, entry in enumerate(stack, 1) if index != args["drop"]]
        else:
            stack = [layer_stack.recorded_args(args) if index == args["replace"] else entry["args"] for index, entry in enumerate(stack, 1)]
        material = layer_stack.restacked(material, base, stack, lambda fresh, recorded: layered(ctx, fresh, recorded))
        return {"material": material.name, action: args[action], "layers": layer_stack.summary(material), "nodes": len(material.node_tree.nodes)}
    layer_stack.keep_base(material)
    preset = layered(ctx, material, args)
    layer_stack.record(material, args, preset.name)
    return {"material": material.name, "preset": preset.name, "mask": args["mask"], "amount": args["amount"], "nodes": len(material.node_tree.nodes),
            "layers": layer_stack.summary(material)}


def layered(ctx, material, args):
    preset, params = chosen_preset(PRESETS, args)
    check_mask_args(material, args)
    output, shader = surface_principled(material)
    graph = Graph(material.node_tree)
    channels = preset.build(graph, preset.prepared(ctx, params)[0])
    mask = mask_value(graph, args)
    for socket_name, key, data_type in BLENDED_INPUTS:
        socket = shader.inputs[socket_name]
        graph.set(socket, graph.mix(mask, graph.source_of(socket), channels[key], data_type))
    if params["bump"] > 0.0:
        layered_height = displacement_of(graph, graph.math("MULTIPLY", channels["height"], mask), params["bump"])
        target = output.inputs["Displacement"]
        if target.is_linked:
            layered_height = graph.vector_math("ADD", target.links[0].from_socket, layered_height)
        graph.set(target, layered_height)
        material.displacement_method = "BUMP"
    graph.layout()
    return preset


def check_mask_args(material, args):
    kinds = mask_kinds(args)
    check_geometric_args(args, kinds)
    if "vertex_color" not in kinds:
        if "layer" in args:
            raise bad_args("layer belongs to the vertex_color mask")
        return
    if "layer" not in args:
        raise bad_args("the vertex_color mask needs layer, the colour attribute to read")
    for obj in users_of(material):
        if obj.type == "MESH" and args["layer"] not in obj.data.color_attributes:
            raise bad_args(f"{obj.name} uses {material.name} but has no colour attribute named {args['layer']}")


def mask_value(graph, args):
    values = [single_mask(graph, args, kind) for kind in mask_kinds(args)]
    return combined(graph, values, args["combine"])


def single_mask(graph, args, kind):
    if kind in GEOMETRIC:
        raw = geometric_mask(graph, args, kind)
        return graph.math("SUBTRACT", 1.0, raw) if args["invert"] else raw
    noise_params = {"seed": args["seed"], "scale": args["mask_scale"], "coordinates": "object"}
    if kind == "noise":
        noise = graph.noise(preset_vector(graph, noise_params, salt=1), 1.0, detail=6.0, roughness=0.6)
        raw = graph.map_range(noise.outputs["Factor"], 0.3, 0.7)
    elif kind == "edges" and args["edge_source"] == "pointiness":
        raw = graph.map_range(graph.node("ShaderNodeNewGeometry").outputs["Pointiness"], 0.5, 0.56)
    elif kind in ("edges", "cavity"):
        raw = occlusion_mask(graph, args["distance"], kind == "edges")
    else:
        raw = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=args["layer"]).outputs["Fac"]
    if args["invert"]:
        raw = graph.math("SUBTRACT", 1.0, raw)
    if kind != "noise" and args["breakup"] > 0.0:
        noise = graph.noise(preset_vector(graph, noise_params, salt=2), 1.0, detail=4.0, roughness=0.6)
        variation = graph.map_range(noise.outputs["Factor"], 0.3, 0.7, 1.0 - args["breakup"], 1.0)
        raw = graph.math("MULTIPLY", raw, variation)
    border = 0.02 + 0.3 * args["softness"]
    middle = (1.0 - args["amount"]) * (1.0 + 2.0 * border) - border
    return graph.map_range(raw, middle - border, middle + border)
