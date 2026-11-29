"""A sun patch on an interior floor keeps its texture: the daylight exposure leaves it a few stops above the room, below
the view transform's clipping, so wood grain and joints stay visible in it. Checked on a small square room."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

SIZE = 96
ROOM_MEDIAN = (0.3, 0.8)
SPECKLE_SHARE = 0.003
LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])


def pixels(path):
    image = bpy.data.images.load(path)
    try:
        data = numpy.array(image.pixels[:], dtype=numpy.float64).reshape(image.size[1], image.size[0], 4)
    finally:
        bpy.data.images.remove(image)
    return data[..., :3] @ LUMINANCE


def speckle_share(luminance):
    """Share of pixels that sit as isolated dark dots in an otherwise even neighbourhood: mould-like specks or volume
    noise on walls, not edges or shadows."""
    windows = numpy.lib.stride_tricks.sliding_window_view(luminance, (5, 5))
    centre = windows[..., 2, 2]
    local = numpy.median(windows.reshape(*windows.shape[:2], 25), axis=-1)
    spread = numpy.percentile(windows.reshape(*windows.shape[:2], 25), 75, axis=-1) - numpy.percentile(windows.reshape(*windows.shape[:2], 25), 25, axis=-1)
    smooth = spread < 0.06 * numpy.maximum(local, 1e-3)
    dark = centre < 0.75 * local
    return float(numpy.mean(dark & smooth))


def test_the_sunlit_floor_keeps_its_texture(bridge):
    bridge.ok("room", rooms=[{"name": "Box", "plan": [[0.0, 0.0], [5.0, 0.0], [5.0, 5.0], [0.0, 5.0]]}],
              openings=[{"name": "south", "at": [2.5, 0.0], "width": 1.0, "height": 1.4, "sill": 0.6}], age=0.0)
    bridge.ok("floor_finish", walls="House_walls", room="Box", pattern="tiles", material="terracotta", size=0.2)
    bridge.ok("sky", sun={"elevation": 40.0, "azimuth": 180.0})
    result = bridge.ok("daylight", walls="House_walls", rays=32, grid=0.6, dust=0.0, exposure="set")
    assert result["exposure"]["highlight_pull"] > 0.0, result["exposure"]
    bridge.ok("add_camera", name="Down", location=[2.5, 1.6, 2.4], target=[2.5, 1.5, 0.0], lens=18.0)
    bridge.ok("render_final", path="patch.png", camera="Down", width=SIZE, height=SIZE, samples=16, device="cpu", preview=False)
    luminance = pixels(os.path.join(bridge.workspace, "patch.png"))
    low, high = numpy.percentile(luminance, 10), numpy.percentile(luminance, 90)
    middle = (low + high) / 2.0
    sunlit, shaded = luminance[luminance > middle], luminance[luminance <= middle]
    assert sunlit.size > SIZE and shaded.size > SIZE, (sunlit.size, shaded.size)
    clipped = numpy.mean(sunlit > 0.97)
    assert clipped < 0.2, f"{clipped:.0%} of the sun patch is clipped to white"
    texture = numpy.std(sunlit) / max(numpy.mean(sunlit), 1e-6)
    shade_texture = numpy.std(shaded) / max(numpy.mean(shaded), 1e-6)
    assert texture > 0.25 * shade_texture and numpy.std(sunlit) > 0.02, (texture, shade_texture)


def test_the_exposed_room_sits_near_middle_grey_with_the_window_rolled_off(bridge):
    bridge.ok("room", rooms=[{"name": "Box", "plan": [[0.0, 0.0], [5.0, 0.0], [5.0, 4.0], [0.0, 4.0]]}],
              openings=[{"name": "south", "at": [2.5, 0.0], "width": 1.4}], age=0.35)
    bridge.ok("floor_finish", walls="House_walls", room="Box")
    bridge.ok("wall_finish", walls="House_walls", room="Box")
    bridge.ok("weather", preset="fair_cumulus", sun={"elevation": 30.0, "azimuth": 190.0}, form="sheet")
    bridge.ok("add_camera", name="Eye", location=[4.3, 3.5, 1.4], target=[1.5, 0.4, 1.0], lens=20.0)
    result = bridge.ok("daylight", walls="House_walls", rays=32, grid=0.8, dust=0.0, camera="Eye")
    assert result["exposure"]["applied"] == "set", result["exposure"]
    bridge.ok("render_final", path="room.png", camera="Eye", width=SIZE, height=SIZE // 2, samples=16, device="cpu", preview=False)
    luminance = pixels(os.path.join(bridge.workspace, "room.png"))
    median = float(numpy.median(luminance))
    assert ROOM_MEDIAN[0] <= median <= ROOM_MEDIAN[1], f"the room's median display luminance {median:.2f} is outside {ROOM_MEDIAN}"
    assert numpy.mean(luminance > 0.97) < 0.15, "more of the frame is clipped than the window"
    assert speckle_share(luminance) < SPECKLE_SHARE, f"{speckle_share(luminance):.2%} of the smooth surfaces carry dark specks"


run(globals())
