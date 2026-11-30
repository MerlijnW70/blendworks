import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy
import numpy as np
from mathutils import Vector

from blendworks_bridge.packs.terrain import land_erosion, land_stats, relief_fields, terrain_kernels
from blendworks_bridge.packs.terrain.limits_land import BORDER_TOLERANCE
from land_helpers import surface

HALF = 200.0


def heights(tree, points):
    found = []
    for x, y in points.tolist():
        hit = tree.ray_cast(Vector((x, y, 1e4)), Vector((0.0, 0.0, -1.0)))[0]
        found.append(np.nan if hit is None else hit.z)
    return np.array(found)


class Hills:
    def evaluate(self, xy, spacing=None, border_distance=None):
        xy = np.asarray(xy, dtype=float)
        heights = 0.09 * xy[:, 0] + 60.0 * np.sin(xy[:, 0] / 900.0) * np.cos(xy[:, 1] / 1100.0) + 25.0 * np.sin(xy[:, 0] / 310.0 + xy[:, 1] / 420.0)
        return heights, np.zeros(len(xy))


def test_distant_relief_cuts_valleys_where_the_water_gathers(bridge):
    relief = land_erosion.ErodedRelief(Hills(), (0.0, 0.0), 6000.0, lambda xy: np.full(len(xy), 1000.0), cells=96)
    assert relief.change > 0.5, relief.change
    cells = 96
    xs = relief.low[0] + (np.arange(cells) + 0.5) * relief.cell
    grid_x, grid_y = np.meshgrid(xs, relief.low[1] + (np.arange(cells) + 0.5) * relief.cell)
    start, _ = Hills().evaluate(np.column_stack([grid_x.ravel(), grid_y.ravel()]))
    start = start.reshape(cells, cells)
    filled, _ = terrain_kernels.priority_flood(start)
    receivers, _ = terrain_kernels.d8(filled, spacing=(relief.cell, relief.cell))
    ordering = terrain_kernels.order(receivers, start.shape)
    area = terrain_kernels.accumulate(ordering, np.full(start.size, relief.cell ** 2)).reshape(start.shape)
    inner = (slice(10, cells - 10), slice(10, cells - 10))
    evolved = start + relief.offset

    def local(heights):
        return (heights - relief_fields.blurred(heights, 3.0))[inner]

    gathered = area[inner]
    channels = gathered > np.percentile(gathered, 95)
    deepened = local(evolved)[channels].mean() - local(start)[channels].mean()
    assert deepened < -0.5, deepened
    edge = np.array([[relief.low[0] + 1.0, 0.0], [0.0, relief.low[1] + 1.0]])
    assert np.allclose(relief.at(edge), 0.0, atol=1e-6)


def test_no_seam_between_near_and_distant_terrain_on_a_ridge(bridge):
    bridge.ok("heightfield", name="ridge", size=[2 * HALF, 2 * HALF], resolution=81, height=1.0, scale=300.0, octaves=1, hurst=0.5, form="none")
    bridge.ok("transform", name="ridge", location=[-HALF, -HALF, 0.0])
    mesh = bpy.data.objects["ridge"].data
    for vertex in mesh.vertices:
        x = vertex.co.x - HALF
        vertex.co.z = 40.0 * np.exp(-(x / 90.0) ** 2) + 0.05 * (vertex.co.y - HALF)
    mesh.update()
    result = bridge.ok("distant_land", terrain=["ridge"], detail=48)
    assert result["border"]["within"], result["border"]
    assert result["erosion"]["mean_change"] > 0.0, result["erosion"]
    region_tree, _, _ = surface("ridge")
    land_tree, _, _ = surface("DistantLand")
    along = np.linspace(-HALF + 0.5, HALF - 0.5, 201)
    for inside, outside in ((HALF - 1e-3, HALF + 1e-3), (-HALF + 1e-3, -HALF - 1e-3)):
        inner = heights(region_tree, np.column_stack([along, np.full_like(along, inside)]))
        outer = heights(land_tree, np.column_stack([along, np.full_like(along, outside)]))
        gap = np.abs(inner - outer)
        assert np.isnan(gap).sum() == 0 and np.nanmax(gap) <= BORDER_TOLERANCE.plain(), np.nanmax(gap)


def test_band_edges_fall_the_same_way_on_every_platform(bridge):
    size = 160
    index = np.arange(size)
    wave = np.cos(2.0 * np.pi * 2.0 * (index[:, None] + index[None, :]) / size)
    wavelengths = land_stats.band_wavelengths(float(size), 1.0)
    variances = land_stats.band_variances(wave, np.ones((size, size), dtype=bool), 1.0, wavelengths)
    edge = wavelengths.index(80.0)
    assert variances[edge] > 2.0 * variances[edge + 1], (wavelengths, variances)


run(globals())
