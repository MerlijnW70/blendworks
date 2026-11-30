"""Aerial perspective inside the cloud volumes: haze between the observer and a cloud dims the cloud's own light by the
transmittance the sheet form uses and adds the airlight of the sky near the horizon in that direction.

Only the segment a camera ray travels is hazed: at a scatter event on a camera ray the share T of the extinction
scatters and the rest absorbs (Cycles scatters colour times density, so the extinction stays the same), which multiplies
the cloud's light by the transmittance T to the observer, and an emission of extinction times (1 - T) times the airlight is
added, so an opaque cloud shows T times its light plus 1 - T of the airlight, however many clouds the ray crosses.
Light bouncing inside the clouds keeps the full albedo.
"""

import math

import numpy as np

from . import cloud_sheet, sky_measure

FIT_ELEVATION = 2.0
FIT_AZIMUTHS = 32


def horizon_airlight(sky):
    """The clear sky's radiance just above the horizon, which is the airlight of the long hazy path there, as
    a + b x + c y over the horizontal view direction (x east, y north), fitted to the stored dome; the measured horizon
    mean when no dome is stored."""
    if "dome" not in sky:
        flat = np.asarray(sky.get("horizon", [0.0, 0.0, 0.0]), dtype=np.float64)
        return flat, np.zeros(3), np.zeros(3)
    angles = np.linspace(0.0, 2.0 * math.pi, FIT_AZIMUTHS, endpoint=False)
    rise = math.radians(FIT_ELEVATION)
    directions = np.stack([np.sin(angles) * math.cos(rise), np.cos(angles) * math.cos(rise), np.full_like(angles, math.sin(rise))], axis=1)
    colour = sky_measure.dome_radiance(sky["dome"], sky["dome_rows"], directions)
    mean = colour.mean(axis=0)
    east = 2.0 * (colour * np.sin(angles)[:, None]).mean(axis=0)
    north = 2.0 * (colour * np.cos(angles)[:, None]).mean(axis=0)
    return mean, east, north


def transmittance(graph, position, layer):
    observer = layer["observer"]
    eye = (observer[0], observer[1], layer["observer_height"])
    distance = graph.vector("LENGTH", graph.vector("SUBTRACT", position, graph.combine(*eye)))
    return cloud_sheet.aerial(graph, distance, layer["base"] + layer["thickness"] * 0.5, layer["visibility"])


def airlight(graph, incoming, fit):
    """The fitted horizon airlight along the view direction, which is the reverse of the incoming vector."""
    mean, east, north = fit
    x, y, _ = graph.separate(incoming)
    length = graph.maximum(graph.math("SQRT", graph.add(graph.mul(x, x), graph.mul(y, y))), 1e-6)
    view_x = graph.div(graph.sub(0.0, x), length)
    view_y = graph.div(graph.sub(0.0, y), length)
    channels = [graph.maximum(graph.add(graph.madd(view_x, float(east[index]), float(mean[index])), graph.mul(view_y, float(north[index]))), 0.0)
                for index in range(3)]
    node = graph.node("ShaderNodeCombineColor")
    for index, channel in enumerate(channels):
        graph.feed(node.inputs[index], channel)
    return node.outputs[0]


def hazed(graph, position, incoming, extinction, layer):
    """The share of the scattered light that reaches the observer, and the emission that the haze adds, per metre."""
    camera = graph.node("ShaderNodeLightPath").outputs["Is Camera Ray"]
    lost = graph.mul(camera, graph.sub(1.0, transmittance(graph, position, layer)))
    seen = graph.sub(1.0, lost)
    emission = graph.node("ShaderNodeEmission")
    graph.feed(emission.inputs["Color"], airlight(graph, incoming, layer["airlight"]))
    graph.feed(emission.inputs["Strength"], graph.mul(extinction, lost))
    return seen, emission
