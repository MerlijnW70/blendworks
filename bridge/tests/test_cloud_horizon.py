import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run
from sky_helpers import FAST, luminance

from blendworks_bridge.packs.render import exr_read

from blendworks_bridge.packs.sky import cloud_shell, cloud_volume

LAYER = {"genus": "cumulus", "coverage": 0.25, "base": 1300.0, "thickness": 750.0, "seed": 2}
COLUMNS = 360
ROWS = 120
SAMPLES = 16
CLOUD_CONTRAST = 0.06
STRAIGHT_RUN = 8
STRAIGHT_SHARE = 0.12
LOWEST_ELEVATION = 1.0
LENS = 50.0
SENSOR = 36.0
AIM = (1000.0, 60.0)
LEAST_EDGES = 150
FAR_BUDGET = 2.0
MOST_STEPS = 400
ELEVATIONS = 400


def horizon_scene(bridge):
    bridge.ok("sky", sun={"elevation": 20.0, "azimuth": 100.0}, exposure="keep")
    bridge.ok("add_camera", name="Eye", location=[0.0, 0.0, 2.0], target=[0.0, AIM[0], 2.0 + AIM[1]], lens=LENS)
    return bridge.ok("clouds", layers=[LAYER], form="volume", bounces=4)


def seen(bridge, name):
    """The view's luminance, denoised so that sampling noise does not draw edges of its own."""
    args = dict(FAST, denoise=True)
    bridge.ok("render_final", path=name + ".exr", camera="Eye", width=COLUMNS, height=ROWS, samples=SAMPLES, **args)
    return luminance(np.asarray(exr_read.read_exr(os.path.join(bridge.workspace, name + ".exr")).stack("", "RGB"), dtype=np.float64))


def row_elevations():
    """Elevation in degrees of the centre of each image row of the Eye camera."""
    pitch = math.degrees(math.atan2(AIM[1], AIM[0]))
    height = SENSOR * ROWS / COLUMNS
    offsets = (ROWS / 2.0 - np.arange(ROWS) - 0.5) * height / ROWS
    return pitch + np.degrees(np.arctan(offsets / LENS))


def lower_edges(cloud):
    """Pixels whose cloud ends just below them: the lower edges of the clouds, as a mask. Rows within
    LOWEST_ELEVATION of the horizon are left out, where the band of far clouds meets the ground in one line."""
    edges = np.zeros_like(cloud)
    edges[:-1] = cloud[:-1] & ~cloud[1:]
    return edges & (row_elevations() >= LOWEST_ELEVATION)[:, None]


def straight_share(edges):
    """Share of the lower-edge pixels lying in level runs of at least STRAIGHT_RUN neighbouring columns on one row."""
    straight = 0
    for row in edges:
        columns = np.nonzero(row)[0]
        if columns.size == 0:
            continue
        breaks = np.nonzero(np.diff(columns) > 1)[0]
        lengths = np.diff(np.concatenate([[-1], breaks, [columns.size - 1]]))
        straight += int(lengths[lengths >= STRAIGHT_RUN].sum())
    return straight / max(int(edges.sum()), 1)


def test_horizon_cloud_bottoms_are_not_straight(bridge):
    """Clouds down to the horizon are volumes whose lower edges are not level lines: few lower-edge pixels lie in
    level runs, where flat sheets and cut bases make long ones (24 % with the sheet beyond 15 km and flat cuts)."""
    horizon_scene(bridge)
    cloudy = seen(bridge, "cloudy")
    bridge.ok("clouds", remove=True)
    clear = seen(bridge, "clear")
    cloud = np.abs(cloudy - clear) / np.maximum(clear, 1e-6) > CLOUD_CONTRAST
    edges = lower_edges(cloud)
    assert int(edges.sum()) >= LEAST_EDGES, int(edges.sum())
    share = straight_share(edges)
    assert share <= STRAIGHT_SHARE, share


def steps_along(layer, rise):
    """Ray-marching steps a ray from the observer at an elevation takes in the near disc and in the far rings."""
    parts = cloud_shell.rings(15_000.0, cloud_volume.outer_reach(layer, 15_000.0))
    low, high = cloud_volume.heights(layer)
    counts = [slab_length(rise, start, end, low, high) / cloud_shell.step_size(start) for start, end in parts]
    return counts[0], sum(counts[1:])


def test_far_rings_reach_the_hazy_horizon_within_the_step_budget(bridge):
    """The volumes reach out to where the layer meets the horizon or the haze. Render time of ray-marched volumes
    follows the steps per ray: over the lowest 15 degrees of sky the far rings take at most FAR_BUDGET times the steps
    of the near disc, and no ray takes more than MOST_STEPS (Cycles stretches steps past its 1024 limit)."""
    result = horizon_scene(bridge)
    parts = [bpy.data.objects[name] for name in result["objects"]["volumes"]]
    assert len(parts) >= 3
    reach = max(max(math.hypot(*corner[:2]) for corner in part.bound_box) for part in parts)
    layer = dict(LAYER, observer=[0.0, 0.0], observer_height=2.0, visibility=60_000.0)
    assert reach >= 0.95 * cloud_volume.outer_reach(layer, 15_000.0), reach
    counts = np.array([steps_along(layer, math.radians(index * 15.0 / ELEVATIONS)) for index in range(ELEVATIONS)])
    near, far = counts.mean(axis=0)
    assert far <= FAR_BUDGET * near, (near, far)
    assert float(counts.sum(axis=1).max()) <= MOST_STEPS, float(counts.sum(axis=1).max())


def test_default_weather_builds_the_new_bases_to_the_horizon(bridge):
    """The default weather (form auto) builds its cumulus as the curved disc and rings, and render_final renders them."""
    bridge.ok("add_camera", name="Eye", location=[0.0, 0.0, 2.0], target=[0.0, 1000.0, 62.0])
    result = bridge.ok("weather", preset="fair_cumulus", haze=False)
    cumulus = [name for name in bpy.data.objects.keys() if "cumulus" in name and bpy.data.objects[name].get("blendworks_weather") is not None]
    rings = [name for name in cumulus if "ring" in name]
    assert result["form"] == "auto" and len(rings) >= 2, (result["form"], cumulus)
    final = bridge.ok("render_final", path="default.png", width=64, height=36, samples=1, denoise=False, preview=False, device="cpu")
    assert final["clouds"]["rendered_as"]["form"] == "volume", final["clouds"]


def slab_length(rise, start, end, low, high):
    """Horizontal distance a ray from the ground at an elevation travels between the heights low and high above the
    curved Earth, within the radii start to end."""
    distances = np.linspace(start, end, 400)
    heights = distances * math.tan(rise) + cloud_shell.drop(distances)
    inside = (heights >= low) & (heights <= high)
    return float(inside.mean() * (end - start) / math.cos(rise))


run(globals())
