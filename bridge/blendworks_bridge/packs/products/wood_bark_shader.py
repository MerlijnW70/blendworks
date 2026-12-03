import numpy

from ...core.nodes import Graph
from ...core.schema import validate
from ..materials.presets import PRESETS
from ..materials.procedural import wire_channels
from ..materials.timber_figure import grain_frame
from ..materials.timber_scans import BARK_SCANS, cached_maps, scan_structure
from ..materials.timber_species import species

RELIEF_ATTRIBUTE = "bark_relief"
LOOK_PROPERTY = "wood_bark_look"
FISSURE_DARKNESS = 0.45
BARK_SPECULAR = 0.2
LICHEN_LIGHTER = 1.25
LICHEN_TINT = (0.95, 1.05, 0.85)
BARK_ROUGHNESS = 0.92
BARK_BUMP_MM = 3.0
SCAN_DETAIL = 0.5
SCAN_RELIEF = 0.35
BARK_SHADER_SOURCE = ("outer bark is dead, dry cork: matt, its plates weathered to the species' grey or brown and split by dark fissures along the stem; "
                      "bark reflects about 10-25 % in the visible and, being dry porous cork, almost no specular light (tree bark spectra in the LOPEX and ECOSTRESS libraries; estimate); furrows 1-5 mm deep on "
                      "branch-size stems (estimate); the plates and fissures come from the materials pack's bark preset in the part's grain direction, the "
                      "scan adds its measured fine cork detail at half strength")


def bark_scan(root, species_name):
    if root is None:
        return None
    entry = BARK_SCANS["conifer" if species(species_name).porosity == "conifer" else "broadleaf"]
    maps = cached_maps(root, entry["id"])
    return dict(entry, maps=maps) if maps else None


def relief_attribute(mesh, values):
    attribute = mesh.attributes.get(RELIEF_ATTRIBUTE) or mesh.attributes.new(RELIEF_ATTRIBUTE, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def preset_params(look, axis):
    colour = list(look["color"])
    return validate(PRESETS["bark"].schema(), {
        "color": colour,
        "fissure_color": [value * FISSURE_DARKNESS for value in colour],
        "lichen_color": [min(1.0, value * LICHEN_LIGHTER * tint) for value, tint in zip(colour, LICHEN_TINT)],
        "grain": axis,
        "fissure_depth": min(1.0, look["depth"]),
        "fissure_spacing": look["spacing"],
        "lenticels": look["lenticels"],
        "roughness": BARK_ROUGHNESS,
        "bump": BARK_BUMP_MM,
    })


def with_scan(graph, channels, scan):
    along, u, v, shift = grain_frame(graph)
    structure = scan_structure(graph, along, u, v, shift, scan)
    detail = graph.math("POWER", graph.math("MAXIMUM", structure["tone"], 0.05), SCAN_DETAIL)
    grey = graph.node("ShaderNodeCombineXYZ", {"X": detail, "Y": detail, "Z": detail}).outputs["Vector"]
    channels = dict(channels, base_color=graph.mix(1.0, channels["base_color"], grey, "RGBA", "MULTIPLY"))
    if structure.get("height") is not None:
        channels["height"] = graph.math("MULTIPLY_ADD", structure["height"], SCAN_RELIEF, channels["height"])
    return channels


def bark_shader(material, look, axis, scan=None):
    params = preset_params(look, axis)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    graph = Graph(tree)
    output = graph.node("ShaderNodeOutputMaterial", is_active_output=True)
    shader = graph.node("ShaderNodeBsdfPrincipled")
    tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    channels = PRESETS["bark"].build(graph, params)
    if scan:
        channels = with_scan(graph, channels, scan)
    wire_channels(graph, material, output, shader, channels, params["bump"])
    shader.inputs["Specular IOR Level"].default_value = BARK_SPECULAR
    graph.layout()
    material.diffuse_color = list(look["color"]) + [1.0]
    material[LOOK_PROPERTY] = axis
    return material
