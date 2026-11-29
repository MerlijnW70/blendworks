import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np

from harness import run
from rock_render_helpers import LUMINANCE, ortho_camera, render_passes

BED_LOG_SPREAD = (0.3, 1.1)
ALONG_BED_SPREAD = 0.1
CLUSTERED_BELOW = 0.9
PIT_LOG_SPREAD = (0.3, 1.0)
SIZE_RANGE = 3.2
ELONGATED_AT_LEAST = 1.3
FINE_VARIATION = 0.03
PATCHY = 0.095
SPECK_CONTRAST = 0.25
SPECK_SHARE = 0.01
LEAST_PITS = 30


def slab(bridge, lithology, side, size=0.4, **extra):
    """A square of rock facing the camera: the side of a slab (normal -y) or its top (normal +z)."""
    half = size / 2.0
    if side:
        vertices = [[-half, 0.0, -half], [half, 0.0, -half], [half, 0.0, half], [-half, 0.0, half]]
    else:
        vertices = [[-half, -half, 0.0], [half, -half, 0.0], [half, half, 0.0], [-half, half, 0.0]]
    bridge.ok("mesh_from_data", name="Slab", vertices=vertices, faces=[[0, 1, 2, 3]])
    bridge.ok("material_procedural", name="Rock", stone=dict({"lithology": lithology, "rind": 0.0, "lichen": 0.0, "moss": 0.0}, **extra))
    bridge.ok("assign_material", name="Slab", material="Rock")


def runs(column):
    """Lengths of the runs of equal values down a column, the first and last (cut by the image) left out."""
    change = np.nonzero(np.abs(np.diff(column)) > 1e-4)[0]
    return np.diff(change)


def test_sandstone_beds_vary_in_thickness_and_along_their_length(bridge):
    """The side of a sandstone slab, 2 m high at 2 mm per pixel, read through the bed AOV: bed thicknesses down the columns
    have a log standard deviation inside BED_LOG_SPREAD, the spread of measured sandstone beds (log-normal, Talling 2001),
    and one bed's thickness changes along its length (the thickness under each row's mid column spreads by more than
    ALONG_BED_SPREAD across the columns), so beds swell and pinch out. Proven by a lattice without jitter and a bed
    coordinate without the pinch field (every bed then has the same thickness)."""
    slab(bridge, "sandstone", True, size=2.0)
    ortho_camera("Side", (0.0, -3.0, 0.0), (90.0, 0.0, 0.0), 2.0, 1000)
    bed = render_passes(bridge.workspace, "beds", aovs=("rock_bed",), samples=1)["rock_bed.X"]
    thickness = np.concatenate([runs(bed[:, column]) for column in range(0, 1000, 50)]).astype(float)
    thickness = thickness[thickness > 2]
    spread = float(np.log(thickness).std())
    assert BED_LOG_SPREAD[0] <= spread <= BED_LOG_SPREAD[1], (spread, len(thickness))
    middle = 500
    along = []
    for column in range(0, 1000, 25):
        values = bed[:, column]
        same = values == values[middle]
        rows = np.nonzero(same)[0]
        along.append(len(rows))
    along = np.array(along, dtype=float)
    assert along.std() / along.mean() > ALONG_BED_SPREAD, along


def blobs(mask):
    """Connected regions (4-neighbour) of a boolean image: their pixel coordinates."""
    seen = np.zeros(mask.shape, dtype=bool)
    found = []
    for start in zip(*np.nonzero(mask)):
        if seen[start]:
            continue
        seen[start] = True
        stack, members = [start], []
        while stack:
            row, column = stack.pop()
            members.append((row, column))
            for other in ((row + 1, column), (row - 1, column), (row, column + 1), (row, column - 1)):
                if 0 <= other[0] < mask.shape[0] and 0 <= other[1] < mask.shape[1] and mask[other] and not seen[other]:
                    seen[other] = True
                    stack.append(other)
        found.append(np.array(members, dtype=float))
    return found


def test_basalt_vesicles_cluster_have_lognormal_sizes_and_follow_the_flow(bridge):
    """The top of a basalt slab at 0.5 mm per pixel, read through the pit AOV: the vesicles' nearest-neighbour index (Clark
    and Evans 1954) is under CLUSTERED_BELOW, clustered, where a regular lattice reads above 1; the log standard deviation
    of their equivalent radii lies in PIT_LOG_SPREAD and the 90th percentile radius is at least SIZE_RANGE times the 10th
    (a log-normal of log deviation 0.6 gives 4.7 before the raster blurs it, equal sizes about 2.7); and their mean aspect, x over y, is at least ELONGATED_AT_LEAST, along
    the flow. Proven by turning the cluster field off (the index rises to about 1), the size spread off and the stretch off."""
    slab(bridge, "basalt", False, size=0.4)
    ortho_camera("Top", (0.0, 0.0, 1.0), (0.0, 0.0, 0.0), 0.4, 800)
    mask = render_passes(bridge.workspace, "vesicles", aovs=("rock_pits",), samples=1)["rock_pits.X"] > 0.5
    found = [blob for blob in blobs(mask) if len(blob) >= 4]
    assert len(found) >= LEAST_PITS, len(found)
    centres = np.array([blob.mean(axis=0) for blob in found])
    gaps = np.linalg.norm(centres[:, None, :] - centres[None, :, :], axis=2)
    np.fill_diagonal(gaps, np.inf)
    index = gaps.min(axis=1).mean() / (0.5 / np.sqrt(len(found) / mask.size))
    assert index < CLUSTERED_BELOW, index
    radii = np.sqrt(np.array([len(blob) for blob in found]) / np.pi)
    assert PIT_LOG_SPREAD[0] <= np.log(radii).std() <= PIT_LOG_SPREAD[1], np.log(radii).std()
    assert np.percentile(radii, 90) / np.percentile(radii, 10) >= SIZE_RANGE, np.percentile(radii, 90) / np.percentile(radii, 10)
    aspect = np.mean([np.ptp(blob[:, 1]) / max(np.ptp(blob[:, 0]), 1.0) for blob in found if len(blob) >= 12])
    assert aspect >= ELONGATED_AT_LEAST, aspect


def test_cobble_surfaces_carry_grain_pits_and_stain(bridge):
    """Weathered sandstone and basalt seen from above at 0.375 mm per pixel: their albedo varies from pixel to pixel by more
    than FINE_VARIATION of its mean; patches of 6 mm vary by more than PATCHY (stain and mottle); more than SPECK_SHARE of
    the pixels stand SPECK_CONTRAST off their surroundings (single grains and specks), not an even plastic colour; and they
    have pits. Proven by dropping the specks and stains (sandstone then loses its specks, basalt its patches)."""
    for lithology in ("sandstone", "basalt"):
        bridge.ok("new_scene")
        slab(bridge, lithology, False, size=0.15, rind=0.6)
        ortho_camera("Top", (0.0, 0.0, 1.0), (0.0, 0.0, 0.0), 0.15, 400)
        channels = render_passes(bridge.workspace, lithology, aovs=("rock_pits",), diffuse_color=True, samples=1)
        luminance = np.stack([channels[f"Diffuse Color.{axis}"] for axis in "RGB"], axis=-1) @ LUMINANCE
        detail = np.abs(np.diff(luminance, axis=1)).mean() / luminance.mean()
        assert detail > FINE_VARIATION, (lithology, detail)
        blocks = luminance.reshape(25, 16, 25, 16).mean(axis=(1, 3))
        assert blocks.std() / blocks.mean() > PATCHY, (lithology, blocks.std() / blocks.mean())
        reach = 7
        padded = np.pad(luminance, reach, mode="edge")
        local = np.mean([padded[reach + dy:reach + dy + 400, reach + dx:reach + dx + 400] for dy in range(-reach, reach + 1, 2) for dx in range(-reach, reach + 1, 2)], axis=0)
        specks = float((np.abs(luminance / local - 1.0) > SPECK_CONTRAST).mean())
        assert specks > SPECK_SHARE, (lithology, specks)
        assert channels["rock_pits.X"].mean() > 0.001, (lithology, channels["rock_pits.X"].mean())


run(globals())
