from .timber_figure import grain_frame, polar, vec
from .timber_species import lab_to_linear

LIVE_ATTRIBUTE = "wood_live"
CAMBIUM = (66.0, 4.0, 14.0)
CAMBIUM_SHARE = 0.25
LIVE_ROUGHNESS = 0.85
RIDGE_ACROSS = 260.0
RIDGE_ALONG = 6.0
RIDGE_HEIGHT = 0.6
LIVE_SOURCE = ("under the bark a log's surface is the outermost sapwood with a film of cambium and bast fibres; peeled and dried it keeps the pale "
               "sapwood colour with a faint grey-tan cast, stays rough and fibrous and keeps the ridges the bark's fissures pressed into it, which no finish "
               "levels; the ridges are relief, not colour (estimates after peeled live-edge slabs)")


def with_live_surface(build):
    def built(graph, params):
        channels = build(graph, params)
        return live_surface(graph, channels)
    return built


def live_surface(graph, channels):
    live = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=LIVE_ATTRIBUTE).outputs["Fac"]
    along, u, v, shift = grain_frame(graph)
    radius, angle = polar(graph, u, v)
    arc = graph.math("MULTIPLY", angle, radius)
    ridges = graph.noise(vec(graph, graph.math("MULTIPLY", arc, RIDGE_ACROSS), graph.math("MULTIPLY_ADD", along, RIDGE_ALONG, shift), 0.0), 1.0, detail=4.0,
                         roughness=0.6).outputs["Fac"]
    out = dict(channels)
    out["base_color"] = graph.mix(graph.math("MULTIPLY", live, CAMBIUM_SHARE), channels["base_color"], lab_to_linear(CAMBIUM))
    out["roughness"] = graph.mix(live, channels["roughness"], LIVE_ROUGHNESS, "FLOAT")
    out["height"] = graph.math("MULTIPLY_ADD", graph.math("MULTIPLY", live, ridges), RIDGE_HEIGHT, channels["height"])
    return out
