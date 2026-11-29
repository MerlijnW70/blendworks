"""Shared pieces of the product material presets: channel sets, the absorbing glass volume and the wear finish."""

from .product_wear import apply_dust, apply_edges, apply_handling, apply_scratches

CONSTANT_TYPES = (int, float, bool, list, tuple)


def channels(base_color, roughness, metallic=0.0, height=1.0, **inputs):
    return {"base_color": base_color, "roughness": roughness, "metallic": metallic, "height": height, "inputs": dict(inputs)}


def absorbing_volume(graph, coefficients):
    """Interior absorption for Cycles: a coefficient of density * (1 - colour) per metre in each channel."""
    largest = max(coefficients)
    if largest <= 0.0:
        return None
    node = graph.node("ShaderNodeVolumeAbsorption")
    node.inputs["Color"].default_value = [1.0 - value / largest for value in coefficients] + [1.0]
    node.inputs["Density"].default_value = largest
    return node.outputs[0]


def finish(graph, p, result, glossy=(), worn_edges=None, scratched=False):
    """Apply wear and dust; the unworn constants of the Principled inputs are kept under constants, so a bake can carry
    them to the baked material even where wear varies them."""
    result["constants"] = {key: value for key, value in result["inputs"].items() if isinstance(value, CONSTANT_TYPES)}
    if scratched:
        result = apply_scratches(graph, p, result)
    if glossy:
        result = apply_handling(graph, p, result, glossy)
    if worn_edges is not None:
        result = apply_edges(graph, p, result, worn_edges)
    result = apply_dust(graph, p, result)
    if isinstance(result["height"], CONSTANT_TYPES):
        result["height"] = None
    return result


def tinted(values, factor):
    return [min(1.0, value * factor) for value in values[:3]]
