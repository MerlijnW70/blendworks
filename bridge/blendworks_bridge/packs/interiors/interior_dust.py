"""Dust in the sunlight: the shaft the sun cuts through each window down to the floor, specks of airborne dust inside it
that glint, and an optional faint forward-scattering haze that makes the beam just perceptible."""

import math
import random

import bpy
from mathutils import Vector

from . import interior_mesh
from ...core.nodes import Graph

SPECKS_PER_CUBIC_METRE = 200.0
SPECK_RADIUS = (0.0003, 0.0008)
BEAM_DENSITY = 0.004
SPECK_COLOUR = [0.9, 0.88, 0.84]
SPECK_OPACITY = 0.35
SURFACE_CLEARANCE = 0.005
BEAM_ANISOTROPY = 0.85
LOWEST_SUN = 0.05
INSET = 0.02


def shaft(opening, sun):
    """The sun's shaft through an opening as eight corners: the opening's rectangle on the room face of the wall, then
    where each corner's ray meets the floor; None when the sun does not shine in through it."""
    sun = Vector(sun)
    inward = Vector((opening["inward"][0], opening["inward"][1], 0.0))
    if sun.z <= LOWEST_SUN or sun.dot(inward) >= 0.0:
        return None
    along = Vector((opening["direction"][0], opening["direction"][1], 0.0))
    centre = Vector((opening["centre"][0], opening["centre"][1], 0.0)) + inward * (opening["thickness"] / 2.0)
    half = opening["width"] / 2.0 - INSET
    top = [centre + along * a + Vector((0.0, 0.0, opening["sill"] + u)) for a, u in
           ((-half, INSET), (half, INSET), (half, opening["height"] - INSET), (-half, opening["height"] - INSET))]
    floor = [corner - sun * (corner.z / sun.z) for corner in top]
    return top + floor


def inside_shaft(corners, share, across, up):
    """A point in the shaft: `across` and `up` place it on the opening, `share` of the way from the opening to the floor."""
    def bilinear(quad):
        low = quad[0].lerp(quad[1], across)
        high = quad[3].lerp(quad[2], across)
        return low.lerp(high, up)

    return bilinear(corners[:4]).lerp(bilinear(corners[4:]), share)


def volume(corners):
    top = (corners[1] - corners[0]).cross(corners[3] - corners[0]).length
    floor = (corners[5] - corners[4]).cross(corners[7] - corners[4]).length
    return (top + floor) / 2.0 * (corners[0] - corners[4]).length * 0.5


def speck_points(shafts, amount, seed, sunlit):
    """Specks spread through each shaft at the density the dust amount gives, kept only where `sunlit` finds the sun
    really reaches them past frames, bars and reveals."""
    generator = random.Random(seed)
    points = []
    for corners in shafts:
        count = int(round(SPECKS_PER_CUBIC_METRE * amount * volume(corners)))
        for _ in range(count):
            share = generator.random() ** 0.8 * 0.97 + 0.01
            point = inside_shaft(corners, share, generator.random(), generator.random())
            radius = generator.uniform(*SPECK_RADIUS)
            if sunlit(point):
                points.append((point, radius))
    return points


def speck_mesh(ctx, name, points, material):
    builder = interior_mesh.Builder()
    for centre, radius in points:
        tips = [centre + Vector(axis) * radius for axis in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
        for a, b in ((0, 2), (2, 1), (1, 3), (3, 0)):
            builder.face([tips[a], tips[b], tips[4]])
            builder.face([tips[b], tips[a], tips[5]])
    return builder.to_object(ctx, name, [material])


def speck_material(name):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    graph = Graph(tree)
    output = graph.node("ShaderNodeOutputMaterial", is_active_output=True)
    through = graph.node("ShaderNodeBsdfTranslucent", {"Color": SPECK_COLOUR})
    glint = graph.node("ShaderNodeBsdfGlossy", {"Color": SPECK_COLOUR, "Roughness": 0.3})
    scatter = graph.node("ShaderNodeMixShader", {"Fac": 0.5})
    graph.links.new(through.outputs[0], scatter.inputs[1])
    graph.links.new(glint.outputs[0], scatter.inputs[2])
    clear = graph.node("ShaderNodeBsdfTransparent", {"Color": [1.0, 1.0, 1.0]})
    mixed = graph.node("ShaderNodeMixShader", {"Fac": SPECK_OPACITY})
    graph.links.new(clear.outputs[0], mixed.inputs[1])
    graph.links.new(scatter.outputs[0], mixed.inputs[2])
    graph.links.new(mixed.outputs[0], output.inputs["Surface"])
    return material


def beam_material(name, density):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    graph = Graph(tree)
    output = graph.node("ShaderNodeOutputMaterial", is_active_output=True)
    medium = graph.node("ShaderNodeVolumeScatter", {"Density": density, "Anisotropy": BEAM_ANISOTROPY})
    graph.links.new(medium.outputs[0], output.inputs["Volume"])
    return material


def beam_mesh(ctx, name, shafts, material):
    builder = interior_mesh.Builder()
    for corners in shafts:
        points = [tuple(point) for point in corners]
        for a, b, c, d in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            builder.face([points[a], points[b], points[c], points[d]])
    return builder.to_object(ctx, name, [material])


def remove(name):
    obj = bpy.data.objects.get(name)
    if obj is not None:
        data = obj.data
        bpy.data.objects.remove(obj)
        if data is not None and data.users == 0:
            bpy.data.meshes.remove(data)


def contrast_loss(density, reach):
    """Share of the contrast a beam of this density takes away over a reach in metres: 1 - exp(-density reach)."""
    return 1.0 - math.exp(-density * reach)
