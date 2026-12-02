"""Product metal presets from measured complex indices: chrome, stainless steel, aluminium, copper and iron, with finishes."""

from ...core.errors import bad_args
from ..materials.procedural import AXIS_VECTORS, preset_vector
from .product_base import channels, finish
from .product_optics import ANODIC_OXIDE_IOR, METALS, metal_parameters
from .product_wear import wear_schema
from ..materials.scratches import around_axis, scratch_lines
from ...core.schema import color, string

FINISHES = {"polished": 0.03, "satin": 0.2, "brushed": 0.2, "anodised": 0.2, "cast": 0.5}
SAND_GRAIN = 0.0004
SAND_FREQUENCY = 1.0 / SAND_GRAIN
CAST_ROUGHNESS_SPREAD = 0.12
MOULD_FREQUENCY = 300.0
MOULD_SHARE = 0.4
CAST_SKINS = {
    "iron": {"color": [0.055, 0.052, 0.049], "metallic": 0.35, "roughness": 0.75, "layer": "magnetite and sand scale on grey-iron castings"},
    "aluminium": {"color": [0.42, 0.42, 0.41], "metallic": 0.8, "roughness": 0.55, "layer": "oxide skin of sand-cast aluminium"},
}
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
                         "anodised: aluminium under a dyed oxide layer; cast: as-cast sand texture, grains of 0.4 mm.", list(FINISHES), "polished"),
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


def sand_cast(graph, p, result):
    position = object_to_world(graph, graph.node("ShaderNodeTexCoord").outputs["Object"])
    grain = graph.noise(position, SAND_FREQUENCY * p["scale"], detail=2.0, roughness=0.6).outputs["Factor"]
    mould = graph.noise(position, MOULD_FREQUENCY * p["scale"], detail=3.0, roughness=0.5).outputs["Factor"]
    surface = graph.math("MULTIPLY_ADD", mould, MOULD_SHARE, graph.math("MULTIPLY", grain, 1.0 - MOULD_SHARE))
    skin = CAST_SKINS.get(p["metal"])
    base = skin["roughness"] if skin else result["roughness"]
    result["roughness"] = graph.math("MULTIPLY_ADD", surface, CAST_ROUGHNESS_SPREAD, base - CAST_ROUGHNESS_SPREAD / 2.0)
    if skin:
        result["base_color"] = skin["color"]
        result["metallic"] = skin["metallic"]
    result["height"] = surface
    return result


def metal(graph, p):
    if p["finish"] == "anodised" and p["metal"] not in ANODISABLE:
        raise bad_args(f"only {', '.join(ANODISABLE)} is anodised; {p['metal']} takes polished, satin or brushed")
    optics = metal_parameters(p["metal"])
    result = channels(optics["base_color"], FINISHES[p["finish"]], 1.0, **{"Specular Tint": optics["specular_tint"]})
    if p["finish"] in ("brushed", "anodised"):
        result = brushed(graph, p, result)
    if p["finish"] == "cast":
        result = sand_cast(graph, p, result)
    if p["finish"] == "anodised":
        result["inputs"].update({"Coat Weight": 1.0, "Coat IOR": ANODIC_OXIDE_IOR, "Coat Roughness": ANODIC_COAT_ROUGHNESS, "Coat Tint": p["anodise_color"]})
    glossy = ("roughness",) if p["finish"] in GLOSSY_FINISHES else ()
    return finish(graph, p, result, glossy=glossy, scratched=True)

