import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run
from sky_helpers import luminance, render

from blendworks_bridge.packs.sky import cloud_base, cloud_field, cloud_layers, sky_nodes

LAYER = {"genus": "cumulus", "coverage": 0.3, "base": 1200.0, "thickness": 600.0, "cell": 600.0, "seed": 4}
LEAST_CLOUDS = 12
SPREAD_LOW = 20.0
SPREAD_HIGH = 80.0
LEAST_RIPPLE = 6.0
LEAST_RISE = 12.0
FRACTUS_LOW = 0.1
FRACTUS_HIGH = 0.6
SOLID = 0.2
BASE_LIFT = 500.0
WINDOW = 40


def relative_density(graph, position, layer):
    return graph.div(cloud_field.density(graph, position, layer), layer["extinction"] * layer["density"])


def fractus_share(graph, position, layer):
    """The fractus term of the density alone, relative to the core density."""
    x, y, z = graph.separate(position)
    u, v = cloud_field.layer_coordinates(graph, x, y, layer)
    share = graph.div(graph.sub(cloud_field.footprint(graph, u, v, layer["seed"]), layer["threshold"]), cloud_field.span_of(layer["threshold"]))
    above = graph.sub(z, cloud_base.local_base(graph, position, u, v, share, layer))
    inside = graph.smooth(0.05, 0.3, share)
    return cloud_base.fractus(graph, position, u, v, inside, above, layer)


def base_height(graph, position, layer):
    """The local base height above the layer base, raised by BASE_LIFT so the emission stays positive, inside clouds."""
    x, y, _ = graph.separate(position)
    u, v = cloud_field.layer_coordinates(graph, x, y, layer)
    share = graph.div(graph.sub(cloud_field.footprint(graph, u, v, layer["seed"]), layer["threshold"]), cloud_field.span_of(layer["threshold"]))
    base = graph.sub(cloud_base.local_base(graph, position, u, v, share, layer), layer["base"] - BASE_LIFT)
    return graph.mul(base, graph.math("GREATER_THAN", share, 0.0))


def emitted(bridge, name, corners, camera, columns, rows, term, layer):
    """Render a plane that emits a term of the cloud field at each of its points, one sample per pixel."""
    layer = cloud_layers.resolve(layer or LAYER, 0, bpy.context.scene, [0.0, 0.0], 7000.0)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners, [], [(0, 1, 2, 3)])
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()
    graph = sky_nodes.Graph(tree)
    position = graph.node("ShaderNodeNewGeometry").outputs["Position"]
    emission = graph.node("ShaderNodeEmission")
    graph.feed(emission.inputs["Strength"], term(graph, position, layer))
    output = graph.node("ShaderNodeOutputMaterial")
    tree.links.new(emission.outputs[0], output.inputs["Surface"])
    mesh.materials.append(material)
    plane = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(plane)
    bridge.ok("set_world", color=[0.0, 0.0, 0.0], strength=0.0)
    bridge.ok("add_camera", name=name + " camera", **camera)
    return luminance(render(bridge, name, columns, 1, name + " camera", rows))


def section(bridge, name, width, low, metres, rows, layer=None, term=relative_density):
    """A term of the cloud field (by default the density relative to the core extinction) on the vertical plane
    y = 0, width metres wide from the height low up, metres per pixel: an exact slice through the clouds of the
    volume form, rows from the top."""
    high = low + rows * metres
    corners = [(-width / 2.0, 0.0, low), (width / 2.0, 0.0, low), (width / 2.0, 0.0, high), (-width / 2.0, 0.0, high)]
    camera = {"location": [0.0, -50.0, (low + high) / 2.0], "rotation": [90.0, 0.0, 0.0], "orthographic_scale": width}
    return emitted(bridge, name, corners, camera, int(round(width / metres)), rows, term, layer)


def base_map(bridge, size, metres):
    """The local base height above the layer base seen from above over a square size metres wide; NaN outside clouds."""
    half = size / 2.0
    height = LAYER["base"]
    corners = [(-half, -half, height), (half, -half, height), (half, half, height), (-half, half, height)]
    camera = {"location": [0.0, 0.0, height + 50.0], "rotation": [0.0, 0.0, 0.0], "orthographic_scale": size}
    pixels = int(round(size / metres))
    lifted = emitted(bridge, "base map", corners, camera, pixels, pixels, base_height, None)
    return np.where(lifted > 1.0, lifted - BASE_LIFT, np.nan)


def lowest(mask, low, metres):
    """Height of the lowest masked pixel in each column, NaN where the column is empty."""
    rows = mask.shape[0]
    heights = np.full(mask.shape[1], np.nan)
    for column in range(mask.shape[1]):
        filled = np.nonzero(mask[:, column])[0]
        if filled.size:
            heights[column] = low + (rows - 1 - filled.max() + 0.5) * metres
    return heights


def clouds_of(heights, least=8):
    """Runs of neighbouring columns with cloud, as (first, last) column pairs, at least `least` columns wide."""
    filled = np.nonzero(~np.isnan(heights))[0]
    if filled.size == 0:
        return []
    breaks = np.nonzero(np.diff(filled) > 1)[0]
    starts = np.concatenate([[filled[0]], filled[breaks + 1]])
    ends = np.concatenate([filled[breaks], [filled[-1]]])
    return [(int(start), int(end)) for start, end in zip(starts, ends) if end - start + 1 >= least]


def middle(first, last):
    quarter = (last - first + 1) // 4
    return slice(first + quarter, last + 1 - quarter)


def survey(bridge):
    """A slice 20 km wide through the lowest 450 m of the layer at 5 m per pixel."""
    low, metres = LAYER["base"] - 250.0, 5.0
    density = section(bridge, "bases", 20_000.0, low, metres, 90)
    return lowest(density > SOLID, low, metres), density


def test_base_heights_spread_by_the_cited_range(bridge):
    """Each cloud's base (the median of its middle columns) differs from the others' by tens of metres, not more."""
    solid, _ = survey(bridge)
    bases = np.array([np.nanmedian(solid[middle(first, last)]) for first, last in clouds_of(solid)])
    assert bases.size >= LEAST_CLOUDS, bases.size
    spread = float(np.std(bases))
    assert SPREAD_LOW <= spread <= SPREAD_HIGH, (spread, bases.round())
    assert float(bases.max() - bases.min()) <= 2.0 * (cloud_base.BASE_RANGE + cloud_base.BASE_SAG), bases.round()


def test_bases_undulate_within_a_cloud(bridge):
    """The base surface itself is not one level: within windows of 400 m under cloud it rises and falls by metres."""
    heights = base_map(bridge, 4000.0, 10.0)
    spreads = []
    for row in range(0, heights.shape[0] - WINDOW + 1, WINDOW):
        for column in range(0, heights.shape[1] - WINDOW + 1, WINDOW):
            window = heights[row:row + WINDOW, column:column + WINDOW]
            if np.mean(~np.isnan(window)) > 0.5:
                spreads.append(float(np.nanstd(window)))
    assert len(spreads) >= 6, len(spreads)
    assert float(np.mean(spreads)) >= LEAST_RIPPLE, spreads


def test_fractus_hang_below_a_share_of_the_bases(bridge):
    """Fractus shreds hang under some clouds, not under all, and only within FRACTUS_DEPTH of their base."""
    solid, _ = survey(bridge)
    low, metres = LAYER["base"] - 250.0, 5.0
    shreds = section(bridge, "fractus", 20_000.0, low, metres, 90, term=fractus_share) > 0.05 * cloud_base.FRACTUS_DENSITY
    clouds = clouds_of(solid)
    assert len(clouds) >= LEAST_CLOUDS, len(clouds)
    hanging = [bool(shreds[:, first:last + 1].any()) for first, last in clouds]
    share = float(np.mean(hanging))
    assert FRACTUS_LOW <= share <= FRACTUS_HIGH, (share, len(clouds))
    deepest = np.nanmin(lowest(shreds, low, metres))
    assert deepest >= LAYER["base"] - cloud_base.BASE_RANGE - cloud_base.BASE_SAG - cloud_base.FRACTUS_DEPTH - 3.0 * cloud_base.BASE_RIPPLE, deepest


def test_density_rises_over_the_base_transition(bridge):
    """Under the middle of the clouds, lined up at the lowest row of the base with density (fractus below it aside),
    the mean density grows from a tenth to four fifths of its highest value in the 80 m above over tens of metres,
    not in one row."""
    metres, rows = 2.0, 200
    low = LAYER["base"] - 150.0
    density = section(bridge, "rise", 4000.0, low, metres, rows, dict(LAYER, seed=7))[::-1]
    reach = int(80.0 / metres)
    solid = lowest(density[::-1] > SOLID, low, metres)
    lined = []
    for first, last in clouds_of(solid, 20):
        centre = middle(first, last)
        for column in range(centre.start, centre.stop):
            profile = density[:, column]
            dense = np.nonzero(profile > SOLID)[0]
            if dense.size == 0:
                continue
            start = int(dense[0])
            while start > 0 and profile[start - 1] > 0.01:
                start -= 1
            if start + reach < rows:
                lined.append(profile[start:start + reach + 1])
    assert len(lined) >= 30, len(lined)
    mean = np.mean(lined, axis=0)
    mean = mean / float(mean.max())
    rise = (np.nonzero(mean >= 0.8)[0][0] - np.nonzero(mean >= 0.1)[0][0]) * metres
    assert LEAST_RISE <= rise <= 3.0 * cloud_base.BASE_TRANSITION, (rise, mean.round(2))


run(globals())
