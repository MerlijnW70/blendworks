import numpy

from ...core.nodes import Graph
from ..materials.timber_figure import grain_frame
from ..materials.timber_scans import BARK_SCANS, cached_maps, scan_structure
from ..materials.timber_species import species

RELIEF_ATTRIBUTE = "bark_relief"
FISSURE_DARKNESS = 0.35
SCAN_FISSURES_SOURCE = "with a scan the fissures are shaded from its measured cork field at pixel scale (dark crevices, lit ridges) and the bark shell keeps only the broad furrows, so no mesh facets show"
INNER_BARK = (0.075, 0.045, 0.03)
BARK_ROUGHNESS = 1.0
BARK_SHADER_SOURCE = ("outer bark is dead, dry cork: matt, its ridges weathered to the species' grey or brown and its fissures dark, opening onto the red-brown "
                      "inner bark; bark reflects about 10-25 % in the visible (tree bark spectra in the LOPEX and ECOSTRESS libraries; estimate)")


def bark_scan(root, species_name):
    if root is None:
        return None
    entry = BARK_SCANS["conifer" if species(species_name).porosity == "conifer" else "broadleaf"]
    maps = cached_maps(root, entry["id"])
    return dict(entry, maps=maps) if maps else None


def scan_detail(graph, scan):
    along, u, v, shift = grain_frame(graph)
    structure = scan_structure(graph, along, u, v, shift, scan)
    return structure["tone"], structure.get("height")


def relief_attribute(mesh, values):
    attribute = mesh.attributes.get(RELIEF_ATTRIBUTE) or mesh.attributes.new(RELIEF_ATTRIBUTE, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def bark_shader(material, look, scan=None):
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    graph = Graph(tree)
    output = graph.node("ShaderNodeOutputMaterial", is_active_output=True)
    shader = graph.node("ShaderNodeBsdfPrincipled")
    tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    relief = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=RELIEF_ATTRIBUTE).outputs["Fac"]
    floor = 1.0 - look["depth"] * 0.7
    ridge = graph.map_range(relief, floor, 1.0, interpolation="SMOOTHSTEP")
    inner = graph.map_range(relief, 0.02, floor * 0.5)
    position = graph.node("ShaderNodeTexCoord").outputs["Object"]
    blotch = graph.noise(position, 18.0, detail=4.0, roughness=0.6).outputs["Fac"]
    weather = graph.map_range(blotch, 0.3, 0.7, 0.8, 1.15)
    detail, height = scan_detail(graph, scan) if scan else (None, None)
    if detail is not None:
        ridge = graph.map_range(detail, 0.5, 1.3, interpolation="SMOOTHSTEP")
    colour = graph.mix(ridge, [value * FISSURE_DARKNESS for value in look["color"]], look["color"])
    colour = graph.mix(graph.math("SUBTRACT", 1.0, inner), colour, list(INNER_BARK))
    colour = graph.mix(1.0, colour, graph.node("ShaderNodeCombineXYZ", {"X": weather, "Y": weather, "Z": weather}).outputs["Vector"], "RGBA", "MULTIPLY")
    graph.set(shader.inputs["Base Color"], colour)
    graph.set(shader.inputs["Roughness"], BARK_ROUGHNESS)
    graph.set(shader.inputs["Specular IOR Level"], 0.15)
    fine = graph.noise(position, 400.0, detail=3.0, roughness=0.7).outputs["Fac"]
    rise = graph.math("MULTIPLY_ADD", fine, 0.15, graph.math("MULTIPLY", blotch, 0.3))
    if height is not None:
        rise = graph.math("MULTIPLY_ADD", height, 2.0, rise)
    bump = graph.node("ShaderNodeBump", {"Height": rise, "Strength": 0.6})
    graph.set(shader.inputs["Normal"], bump.outputs["Normal"])
    material.diffuse_color = list(look["color"]) + [1.0]
    return material
