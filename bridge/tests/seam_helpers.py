import os

import bpy
import numpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from blendworks_bridge.packs.render import exr_read
from final_helpers import EXACT

JOIN = 40.0
WIDTH = 160
HEIGHT = 90
LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])


def seam_scene(bridge, budget=400_000, **cover):
    """A covered near plot that ends at y = JOIN against bare ground of the same material, the camera low at its near end
    looking across the join: the lake's land tile and the ground beyond it in small."""
    bridge.ok("add_primitive", type="plane", name="Near", size=JOIN, location=[0.0, JOIN / 2.0, 0.0])
    for cuts in (9, 3):
        bridge.ok("subdivide", name="Near", cuts=cuts)
    bridge.ok("add_primitive", type="plane", name="Beyond", size=4.0 * JOIN, location=[0.0, 3.0 * JOIN, 0.0])
    for cuts in (9, 3):
        bridge.ok("subdivide", name="Beyond", cuts=cuts)
    bridge.ok("material_procedural", name="Meadow", grass_ground={"density": 0.3, "dryness": 0.9})
    for name in ("Near", "Beyond"):
        bridge.ok("assign_material", name=name, material="Meadow")
    bridge.ok("add_camera", name="Eye", location=[0.0, 1.0, 2.5], target=[0.0, 70.0, 0.0], lens=60.0)
    bridge.ok("add_light", type="sun", name="Sun", rotation=[50.0, 0.0, 30.0], energy=4.0)
    bridge.ok("set_world", color=[0.35, 0.45, 0.6], strength=1.0)
    grass = {"name": "grass", "element": "grass", "density": 120.0, "variants": 2, "form": "cards"}
    return bridge.ok("ground_cover", target="Near", populations=[grass], camera="Eye", near=15.0, view_only=True, budget=budget, seed=4, **cover)


def frame(bridge, path, shading, samples=16):
    bridge.ok("render_final", path=path, camera="Eye", width=WIDTH, height=HEIGHT, samples=samples, shading=shading, **EXACT)
    return exr_read.read_exr(os.path.join(bridge.workspace, path)).stack("", "RGB")


def row_of(y, ground):
    scene = bpy.context.scene
    point = world_to_camera_view(scene, bpy.data.objects["Eye"], Vector((0.0, y, ground(y))))
    return int(round((1.0 - point.y) * HEIGHT))


def flat(y):
    return 0.0


def band(pixels, near_y, far_y, ground=flat):
    """Mean colour of the rows that show ground between near_y and far_y (on the line x = 0, at the height ground(y)),
    in the middle half of the frame."""
    top, bottom = sorted((row_of(far_y, ground), row_of(near_y, ground)))
    rows = pixels[top:max(bottom, top + 1), WIDTH // 4: 3 * WIDTH // 4]
    return rows.reshape(-1, 3).mean(axis=0)


def contrast(first, second):
    """(luminance contrast, hue contrast) of two linear colours: the ratio of luminances as a share, and the distance of
    their chromaticities."""
    a, b = float(first @ LUMINANCE), float(second @ LUMINANCE)
    chroma = numpy.abs(first / max(first.sum(), 1e-9) - second / max(second.sum(), 1e-9)).sum()
    return abs(a - b) / max(min(a, b), 1e-9), float(chroma)


BANDS = {"whole": (-28.0, -20.0), "fading": (-16.0, -8.0), "inside": (-8.0, -0.5), "outside": (0.5, 8.0), "beyond": (8.0, 24.0)}


def seam_bands(pixels, join=JOIN, ground=flat):
    """Mean colours of bands of ground at these offsets in metres from the join: whole cover, the fade, either side of
    the join and the bare ground beyond."""
    return {name: band(pixels, join + near, join + far, ground) for name, (near, far) in BANDS.items()}


FLOOR = 0.02


def seam_verdict(bands):
    """(contrast across the join, contrast between the two bands before it on the near side), each as (luminance, hue),
    the latter at least FLOOR: a luminance step of 2 percent or a chromaticity shift of 0.02 does not read as a break."""
    across = contrast(bands["inside"], bands["outside"])
    same = contrast(bands["fading"], bands["inside"])
    return across, (max(FLOOR, same[0]), max(FLOOR, same[1]))
