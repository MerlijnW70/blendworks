"""Shader masks of use and age in world space: distance to walking lines and touch points, boxes on walls, sunlit floor
patches, pane corners, and the layering of a worn preset through such a mask."""

import json

from ..materials.commands.procedural import BLENDED_INPUTS
from ...core.nodes import Graph
from ..materials.presets import PRESETS
from ..materials.procedural import displacement_of, preset_vector, surface_principled
from ...core.schema import validate

LINE_WIDTH = 1e-4
WEAR_PROPERTY = "blendworks_wear_layers"
LUMA = (0.2126, 0.7152, 0.0722)


def position(graph):
    return graph.node("ShaderNodeNewGeometry").outputs["Position"]


def segment_distance(graph, point, a, b):
    """Distance in metres from the shading point to the segment from a to b."""
    ab = [b[index] - a[index] for index in range(3)]
    span = sum(value * value for value in ab)
    relative = graph.vector_math("SUBTRACT", point, list(a))
    if span <= 1e-12:
        return graph.vector_math("LENGTH", relative)
    share = graph.math("DIVIDE", graph.vector_math("DOT_PRODUCT", relative, ab), span, clamp=True)
    nearest = graph.vector_math("SCALE", ab, None, scale=share)
    return graph.vector_math("DISTANCE", relative, nearest)


def polyline_distance(graph, point, points):
    result = None
    for a, b in zip(points, points[1:]):
        distance = segment_distance(graph, point, a, b)
        result = distance if result is None else graph.math("MINIMUM", result, distance)
    return result if result is not None else segment_distance(graph, point, points[0], points[0])


def falloff(graph, distance, near, far):
    return graph.map_range(distance, near, far, 1.0, 0.0, "SMOOTHSTEP")


def lines_mask(graph, lines, width, spread):
    """1 on walking lines (polylines in the plan, z ignored) fading out over spread metres beyond half the width."""
    flat = graph.vector_math("MULTIPLY", position(graph), [1.0, 1.0, 0.0])
    result = None
    for line in lines:
        points = [(x, y, 0.0) for x, y in line]
        mask = falloff(graph, polyline_distance(graph, flat, points), width / 2.0, width / 2.0 + spread)
        result = mask if result is None else graph.math("MAXIMUM", result, mask)
    return result


def points_mask(graph, centres, radius):
    point = position(graph)
    result = None
    for centre in centres:
        mask = falloff(graph, graph.vector_math("DISTANCE", point, list(centre)), radius * 0.2, radius)
        result = mask if result is None else graph.math("MAXIMUM", result, mask)
    return result


def box_mask(graph, centre, along, up_range, half_width, depth, edge):
    """A soft rectangle on a wall: half_width along the horizontal direction `along`, between the heights in up_range,
    within depth metres of the wall plane through centre."""
    relative = graph.vector_math("SUBTRACT", position(graph), list(centre))
    normal = (-along[1], along[0], 0.0)
    across = graph.math("ABSOLUTE", graph.vector_math("DOT_PRODUCT", relative, [along[0], along[1], 0.0]))
    off = graph.math("ABSOLUTE", graph.vector_math("DOT_PRODUCT", relative, list(normal)))
    height = graph.node("ShaderNodeSeparateXYZ", {"Vector": position(graph)}).outputs["Z"]
    side = graph.map_range(across, half_width - edge, half_width, 1.0, 0.0, "SMOOTHSTEP")
    low = graph.map_range(height, up_range[0], up_range[0] + edge, 0.0, 1.0, "SMOOTHSTEP")
    high = graph.map_range(height, up_range[1] - edge, up_range[1], 1.0, 0.0, "SMOOTHSTEP")
    near = graph.map_range(off, depth * 0.5, depth, 1.0, 0.0)
    return graph.math("MULTIPLY", graph.math("MULTIPLY", side, near), graph.math("MULTIPLY", low, high))


def quad_mask(graph, quad, edge):
    """A soft convex quad on the floor plan: 1 inside the corners given counter-clockwise, fading over edge metres."""
    point = graph.vector_math("MULTIPLY", position(graph), [1.0, 1.0, 0.0])
    result = None
    for index, a in enumerate(quad):
        b = quad[(index + 1) % len(quad)]
        inward = [-(b[1] - a[1]), b[0] - a[0], 0.0]
        length = max((inward[0] ** 2 + inward[1] ** 2) ** 0.5, 1e-9)
        inward = [value / length for value in inward]
        side = graph.vector_math("DOT_PRODUCT", graph.vector_math("SUBTRACT", point, [a[0], a[1], 0.0]), inward)
        mask = graph.map_range(side, -edge, edge, 0.0, 1.0, "SMOOTHSTEP")
        result = mask if result is None else graph.math("MULTIPLY", result, mask)
    return result


def crack_mask(graph, cracks, seed):
    """Hairline cracks: polylines on walls, a fraction of a millimetre wide, wandering by noise of the position."""
    point = position(graph)
    wobble = graph.noise(graph.vector_math("ADD", point, [seed * 1.37, seed * 2.11, 0.0]), 18.0, detail=4.0, roughness=0.7)
    jitter = graph.vector_math("SCALE", graph.vector_math("SUBTRACT", wobble.outputs["Color"], [0.5, 0.5, 0.5]), None, scale=0.006)
    moved = graph.vector_math("ADD", point, jitter)
    result = None
    for crack in cracks:
        distance = polyline_distance(graph, moved, crack["points"])
        mask = graph.map_range(distance, crack["width"] * 0.5, crack["width"] * 1.5, 1.0, 0.0)
        result = mask if result is None else graph.math("MAXIMUM", result, mask)
    return result


def uv_edge_mask(graph, reach):
    """1 near the borders of a 0..1 UV square, strongest in its corners: dirt that gathers at the edges of panes."""
    uv = graph.node("ShaderNodeSeparateXYZ", {"Vector": graph.node("ShaderNodeTexCoord").outputs["UV"]})
    edges = []
    for axis in ("X", "Y"):
        value = uv.outputs[axis]
        near = graph.math("MINIMUM", value, graph.math("SUBTRACT", 1.0, value))
        edges.append(graph.map_range(near, 0.0, reach, 1.0, 0.0, "SMOOTHSTEP"))
    either = graph.math("MAXIMUM", edges[0], edges[1])
    both = graph.math("MULTIPLY", edges[0], edges[1])
    return graph.math("MAXIMUM", graph.math("MULTIPLY", either, 0.5), both)


def breakup(graph, mask, scale, amount, seed):
    noise = graph.noise(preset_vector(graph, {"seed": seed, "scale": scale, "coordinates": "object"}, salt=5), 1.0, detail=5.0, roughness=0.6)
    patchy = graph.map_range(noise.outputs["Factor"], 0.5 - 0.25 * amount, 0.65, 0.0, 1.0)
    return graph.math("MULTIPLY", mask, patchy)


def layer(material, overlay, build_mask, strength=1.0, kind="wear"):
    """Blend a procedural preset over a material where a mask built on its node graph is 1, scaled by strength. The
    material records each layer's kind (wear, contact soiling, relief shadow or a finish's own pattern) and the
    albedo of its overlay, so what wear may do to a colour can be checked."""
    if strength <= 0.0:
        return
    name, params = next(iter(overlay.items()))
    preset = PRESETS[name]
    params = validate(preset.schema(), params)
    output, shader = surface_principled(material)
    graph = Graph(material.node_tree)
    channels = preset.build(graph, params)
    mask = graph.math("MULTIPLY", build_mask(graph), min(strength, 1.0), clamp=True)
    for socket_name, key, data_type in BLENDED_INPUTS:
        socket = shader.inputs[socket_name]
        graph.set(socket, graph.mix(mask, graph.source_of(socket), channels[key], data_type))
    if params["bump"] > 0.0 and channels.get("height") is not None:
        layered = displacement_of(graph, graph.math("MULTIPLY", channels["height"], mask), params["bump"])
        target = output.inputs["Displacement"]
        if target.is_linked:
            layered = graph.vector_math("ADD", target.links[0].from_socket, layered)
        graph.set(target, layered)
        material.displacement_method = "BUMP"
    record(material, name, params, kind)
    graph.layout()


def overlay_albedo(params):
    for key in ("color", "light_color", "body_color", "glaze_tint"):
        if key in params:
            return sum(weight * value for weight, value in zip(LUMA, params[key][:3]))
    return None


def record(material, name, params, kind):
    found = json.loads(material.get(WEAR_PROPERTY, "[]"))
    found.append({"preset": name, "kind": kind, "albedo": overlay_albedo(params)})
    material[WEAR_PROPERTY] = json.dumps(found)


def layers_of(material):
    return json.loads(material.get(WEAR_PROPERTY, "[]"))


def relief(material, scale, depth_mm, stretch=(1.0, 1.0, 1.0)):
    """Add a fine bump to a material: roller stipple and waviness of plaster, dents of a floor."""
    output, _ = surface_principled(material)
    graph = Graph(material.node_tree)
    vector = graph.vector_math("MULTIPLY", position(graph), list(stretch))
    noise = graph.noise(vector, scale, detail=6.0, roughness=0.55)
    layered = displacement_of(graph, noise.outputs["Factor"], depth_mm)
    target = output.inputs["Displacement"]
    if target.is_linked:
        layered = graph.vector_math("ADD", target.links[0].from_socket, layered)
    graph.set(target, layered)
    material.displacement_method = "BUMP"
