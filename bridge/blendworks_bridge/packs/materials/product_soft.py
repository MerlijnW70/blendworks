"""Product material presets of soft dielectrics: leather with its grain, rubber and paper with its fibres."""

import math

from ...core.limits import FRACTION
from ..materials.procedural import preset_vector, stretched
from .product_base import channels, finish, tinted
from .product_wear import wear_schema
from ...core.schema import color, length, number

LEATHER_CREASE = 0.12
LEATHER_BURNISH = 0.6
BURNISHED_ROUGHNESS = 0.3
RUBBED_RUBBER_ROUGHNESS = 0.45
PAPER_FIBRE_LENGTH = 0.002
PAPER_GRIME = 0.75
DIELECTRIC_IOR = 1.5


def leather_schema():
    return {
        "color": color("Leather colour, linear RGB.", [0.13, 0.06, 0.025], False),
        "roughness": number("Average roughness of the grain surface.", 0.0, FRACTION, 0.45),
        "grain_size": length("Size of the pebbled grain cells in metres; full-grain cowhide is about 1.5 mm.", 0.0015),
        **wear_schema(),
    }


def leather(graph, p):
    cells = graph.voronoi(preset_vector(graph, p, salt=31), 1.0 / p["grain_size"], feature="DISTANCE_TO_EDGE")
    crease = graph.map_range(cells.outputs["Distance"], 0.0, LEATHER_CREASE, 1.0, 0.0)
    shade = graph.mix(crease, p["color"], tinted(p["color"], 0.6))
    roughness = graph.math("MULTIPLY_ADD", crease, 0.1, p["roughness"], clamp=True)
    result = channels(shade, roughness, height=graph.math("SUBTRACT", 1.0, crease), IOR=DIELECTRIC_IOR)
    worn = {"base_color": tinted(p["color"], LEATHER_BURNISH), "roughness": BURNISHED_ROUGHNESS}
    return finish(graph, p, result, worn_edges=worn)


def rubber_schema():
    return {
        "color": color("Rubber colour, linear RGB; carbon-black filled rubber is near black.", [0.025, 0.025, 0.025], False),
        "roughness": number("Average roughness.", 0.0, FRACTION, 0.75),
        **wear_schema(),
    }


def rubber(graph, p):
    texture = graph.noise(preset_vector(graph, p, salt=32), 2000.0, detail=2.0).outputs["Factor"]
    roughness = graph.math("MULTIPLY_ADD", texture, 0.08, p["roughness"] - 0.04, clamp=True)
    result = channels(p["color"], roughness, height=texture, IOR=DIELECTRIC_IOR)
    return finish(graph, p, result, worn_edges={"roughness": RUBBED_RUBBER_ROUGHNESS})


def paper_schema():
    return {
        "color": color("Paper colour, linear RGB; office paper is a near-neutral white.", [0.8, 0.79, 0.75], False),
        "roughness": number("Average roughness.", 0.0, FRACTION, 0.85),
        "fibre_axis": number("Machine direction of the fibres as an angle about the object's z axis, 0 to 1 of a half turn.", 0.0, FRACTION, 0.0),
        **wear_schema(),
    }


def paper(graph, p):
    vector = preset_vector(graph, p, salt=33)
    rotation = graph.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    graph.set(rotation.inputs["Vector"], vector)
    rotation.inputs["Angle"].default_value = p["fibre_axis"] * math.pi
    fibres = graph.noise(stretched(graph, rotation.outputs["Vector"], "x", 0.25, 1.0), 1.0 / PAPER_FIBRE_LENGTH, detail=4.0, roughness=0.6).outputs["Factor"]
    shade = graph.mix(graph.map_range(fibres, 0.3, 0.7, 0.0, 0.08), p["color"], tinted(p["color"], 0.9))
    result = channels(shade, p["roughness"], height=fibres, IOR=DIELECTRIC_IOR)
    worn = {"base_color": tinted(p["color"], PAPER_GRIME), "roughness": min(1.0, p["roughness"] + 0.05)}
    return finish(graph, p, result, worn_edges=worn)
