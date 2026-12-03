import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])
PREVIEW = 96


def daylit_room(bridge, sun=(35.0, 180.0), sill=0.9, height=1.35):
    bridge.ok("room", rooms=[{"name": "Den", "plan": [[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0]]}],
              openings=[{"name": "w", "at": [2.0, 0.0], "width": 1.2, "sill": sill, "height": height}], age=0.0)
    bridge.ok("window", walls="House_walls", opening="w")
    bridge.ok("sky", sun={"elevation": sun[0], "azimuth": sun[1]})
    bridge.ok("daylight", walls="House_walls", rays=32, grid=0.8, dust=0.0, beam=False)


def preview_pixels(bridge, name, **args):
    result = bridge.ok("render_preview", resolution=PREVIEW, samples=8, device="cpu", **args)
    path = os.path.join(bridge.workspace, f"{name}.png")
    with open(path, "wb") as file:
        file.write(base64.b64decode(result["images"][0]["data"]))
    image = bpy.data.images.load(path)
    try:
        return numpy.array(image.pixels[:], dtype=numpy.float64).reshape(PREVIEW, PREVIEW, 4)[..., :3]
    finally:
        bpy.data.images.remove(image)


def test_a_clay_close_up_inside_a_daylit_room_is_lit_through_the_glazing(bridge):
    daylit_room(bridge)
    bridge.ok("add_primitive", type="cube", name="Box", size=0.5, location=[2.0, 1.5, 0.25])
    clay = preview_pixels(bridge, "clay", focus={"object": "Box"}, shading="clay") @ LUMINANCE
    assert clay.mean() > 0.1, clay.mean()


def test_a_close_up_from_beyond_a_wall_sees_through_it_to_the_subject(bridge):
    daylit_room(bridge)
    bridge.ok("add_primitive", type="cube", name="Box", size=0.4, location=[0.8, 2.0, 0.6])
    bridge.ok("add_material", name="Red", base_color=[0.8, 0.02, 0.02])
    bridge.ok("assign_material", name="Box", material="Red")
    image = preview_pixels(bridge, "through", focus={"object": "Box", "width": 2.4, "direction": [-1.0, 0.0, 0.2]}, shading="shaded")
    middle = image[PREVIEW // 2 - 4:PREVIEW // 2 + 4, PREVIEW // 2 - 4:PREVIEW // 2 + 4].mean(axis=(0, 1))
    assert middle[0] > 2.0 * middle[1], middle


def floor_luminance(bridge, centre, y_values):
    bridge.ok("add_camera", name="Down", location=[centre[0], centre[1], 2.3], rotation=[0.0, 0.0, 0.0], orthographic_scale=1.6)
    bridge.ok("render_final", path="floor.png", camera="Down", width=80, height=80, samples=16, device="cpu", preview=False, denoise=False)
    image = bpy.data.images.load(os.path.join(bridge.workspace, "floor.png"))
    try:
        pixels = numpy.array(image.pixels[:], dtype=numpy.float64).reshape(80, 80, 4)[..., :3] @ LUMINANCE
    finally:
        bpy.data.images.remove(image)
    rows = [int((y - (centre[1] - 0.8)) / 1.6 * 80) for y in y_values]
    return [float(pixels[row - 2:row + 3, 25:31].mean()) for row in rows]


def test_a_table_top_in_the_sun_cuts_its_shadow_out_of_the_floor_patch(bridge):
    daylit_room(bridge, sun=(30.0, 180.0), sill=0.6, height=1.4)
    bridge.ok("wood_stock", name="Top", start=[1.2, 1.2, 0.75], end=[2.8, 1.2, 0.75], width=0.4, thickness=0.04, species="pine", cut="flat_sawn")
    lit_near, shadow, lit_far = floor_luminance(bridge, (2.0, 2.45), (1.85, 2.5, 3.15))
    assert shadow < 0.5 * min(lit_near, lit_far), (lit_near, shadow, lit_far)


if __name__ == "__main__":
    run(globals())
