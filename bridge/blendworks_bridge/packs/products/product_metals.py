"""Product metal presets from measured complex indices: chrome, stainless steel, aluminium, copper and iron, with finishes."""

from ...core.errors import bad_args
from ..materials.procedural import AXIS_VECTORS, preset_vector
from .product_base import channels, finish
from .product_optics import ANODIC_OXIDE_IOR, METALS, metal_parameters
from .product_wear import wear_schema
from ..materials.scratches import around_axis, scratch_lines
from ...core.schema import color, string

FINISHES = {"polished": 0.03, "satin": 0.2, "brushed": 0.2, "anodised": 0.2}
GLOSSY_FINISHES = ("polished",)
BRUSH_ANISOTROPY = 0.75
BRUSH_WIDTH = 0.3
BRUSH_FREQUENCY = 240.0
BRUSH_ROUGHNESS = 0.05
ANODIC_COAT_ROUGHNESS = 0.08
ANODISABLE = ("aluminium",)


def metal_schema():
    return {
        "metal": string("Metal whose measured complex index (n, k) sets the reflectance and edge tint: chrome, stainless steel, aluminium, copper or iron.",
                        list(METALS), "stainless"),
        "finish": string("polished: mirror; satin: fine even sheen; brushed: grain along scratch_direction with stretched highlights; "
                         "anodised: aluminium under a dyed oxide layer.", list(FINISHES), "polished"),
        "anodise_color": color("anodised: dye colour of the oxide layer, linear RGB.", [0.08, 0.2, 0.6], False),
        **wear_schema(scratches=True),
    }


def object_to_world(graph, vector):
    node = graph.node("ShaderNodeVectorTransform", vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD")
    graph.set(node.inputs["Vector"], vector)
    return node.outputs["Vector"]


def brush_tangent(graph, p):
    """Direction of the brush grain in world space: along an axis, around an axis, or along the UV map."""
    direction = p["scratch_direction"]
    if direction in AXIS_VECTORS:
        return object_to_world(graph, AXIS_VECTORS[direction])
    if direction in ("u", "v"):
        along_u = graph.node("ShaderNodeTangent", direction_type="UV_MAP").outputs["Tangent"]
        if direction == "u":
            return along_u
        normal = graph.node("ShaderNodeNewGeometry").outputs["Normal"]
        return graph.vector_math("CROSS_PRODUCT", normal, along_u)
    position = graph.node("ShaderNodeTexCoord").outputs["Object"]
    return object_to_world(graph, graph.vector_math("CROSS_PRODUCT", around_axis(p), position))


def brushed(graph, p, result):
    grain = scratch_lines(graph, preset_vector(graph, p, salt=21), p, BRUSH_WIDTH, BRUSH_FREQUENCY)
    result["roughness"] = graph.math("MULTIPLY_ADD", grain, BRUSH_ROUGHNESS, result["roughness"])
    result["inputs"]["Anisotropic"] = BRUSH_ANISOTROPY
    result["inputs"]["Tangent"] = brush_tangent(graph, p)
    return result


def metal(graph, p):
    if p["finish"] == "anodised" and p["metal"] not in ANODISABLE:
        raise bad_args(f"only {', '.join(ANODISABLE)} is anodised; {p['metal']} takes polished, satin or brushed")
    optics = metal_parameters(p["metal"])
    result = channels(optics["base_color"], FINISHES[p["finish"]], 1.0, **{"Specular Tint": optics["specular_tint"]})
    if p["finish"] in ("brushed", "anodised"):
        result = brushed(graph, p, result)
    if p["finish"] == "anodised":
        result["inputs"].update({"Coat Weight": 1.0, "Coat IOR": ANODIC_OXIDE_IOR, "Coat Roughness": ANODIC_COAT_ROUGHNESS, "Coat Tint": p["anodise_color"]})
    glossy = ("roughness",) if p["finish"] in GLOSSY_FINISHES else ()
    return finish(graph, p, result, glossy=glossy, scratched=True)

