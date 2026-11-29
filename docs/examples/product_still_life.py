import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge import Handler

import scene_profile

PROFILE = scene_profile.load("product-still-life")
OUT = PROFILE.out
SEGMENTS = int(os.environ.get("BLENDWORKS_LATHE_SEGMENTS", PROFILE.choose(64, 128)))
HANDLER = None
LOG = []


def cmd(name, /, **args):
    started = time.perf_counter()
    reply = HANDLER.handle({"cmd": name, "args": args})
    if not reply["ok"]:
        raise RuntimeError(f"{name}: {reply['error']['message']}")
    LOG.append({"cmd": name, "seconds": round(time.perf_counter() - started, 3)})
    print(f"ok {name} {LOG[-1]['seconds']} s", flush=True)
    return reply["result"]


def rim(x, z, wall, steps=6):
    """A rounded lip from the outer to the inner wall at height z, a half circle of the wall's thickness."""
    radius = wall / 2.0
    return [[x - radius + radius * math.cos(math.pi * k / steps), z + radius * math.sin(math.pi * k / steps)] for k in range(steps + 1)]


def tumbler(top, bottom, height, wall, base):
    outer = [[0.0, 0.0], [bottom - 0.002, 0.0], [bottom, 0.0015], [top, height]]
    inner = [[top - wall, height], [bottom - wall * 1.4, base + 0.002], [bottom - wall * 1.4 - 0.003, base], [0.0, base]]
    return outer + rim(top, height, wall)[1:-1] + inner


def mug(radius, height, wall, base):
    outer = [[0.0, 0.0], [radius - 0.006, 0.0], [radius - 0.002, 0.0015], [radius, 0.006], [radius, height]]
    inner = [[radius - wall, height], [radius - wall, base + 0.006], [radius - wall - 0.006, base], [0.0, base]]
    return outer + rim(radius, height, wall)[1:-1] + inner


def bottle(radius, shoulder, neck, height):
    rounded = [[radius - 0.004 + 0.004 * math.sin(math.pi * 0.5 * k / 4), 0.004 - 0.004 * math.cos(math.pi * 0.5 * k / 4)] for k in range(5)]
    dome = [[neck + (radius - neck) * math.cos(math.pi * 0.5 * k / 6), shoulder + (height - 0.02 - shoulder) * math.sin(math.pi * 0.5 * k / 6)] for k in range(7)]
    return [[0.0, 0.0]] + rounded + dome + [[neck, height], [0.0, height]]


def shaker(radius, height):
    dome = [[radius * math.cos(math.pi * 0.5 * k / 8), height - radius * 0.6 + radius * 0.6 * math.sin(math.pi * 0.5 * k / 8)] for k in range(9)]
    return [[0.0, 0.0], [radius - 0.002, 0.0], [radius, 0.002]] + dome


def turned(name, profile, location, material):
    cmd("lathe", name=name, profile=profile, segments=SEGMENTS)
    cmd("transform", name=name, location=location)
    cmd("assign_material", name=name, material=material)


def backdrop():
    """A seamless studio paper sweep: a flat floor curving up into a wall."""
    width, depth, height, radius, steps = 2.4, 1.2, 1.2, 0.35, 16
    profile = [[-depth / 2.0, 0.0], [0.4 - radius, 0.0]]
    profile += [[0.4 - radius + radius * math.sin(math.pi * 0.5 * k / steps), radius - radius * math.cos(math.pi * 0.5 * k / steps)] for k in range(1, steps + 1)]
    profile += [[0.4, height]]
    vertices = [[x, y, z] for x in (-width / 2.0, width / 2.0) for y, z in profile]
    count = len(profile)
    faces = [[k, k + 1, count + k + 1, count + k] for k in range(count - 1)]
    cmd("mesh_from_data", name="backdrop", vertices=vertices, faces=faces)
    cmd("shade_smooth", name="backdrop")
    cmd("material_procedural", name="studio_paper", paper={"color": [0.2, 0.2, 0.2], "roughness": 0.9})
    cmd("assign_material", name="backdrop", material="studio_paper")


def materials():
    cmd("material_procedural", name="clear_glass", glass={"glass": "soda_lime", "wear": 0.25})
    cmd("material_procedural", name="glazed_mug", ceramic={"glaze_tint": [0.12, 0.3, 0.55], "wear": 0.3})
    cmd("material_procedural", name="red_paint", paint={"color": [0.42, 0.03, 0.02], "substrate": "steel", "wear": 0.5, "dust": 0.25})
    cmd("material_procedural", name="chrome", metal={"metal": "chrome", "finish": "polished", "wear": 0.5, "scratch_direction": "around_z"})
    cmd("material_procedural", name="bottle_plastic", plastic={"color": [0.6, 0.82, 0.92], "finish": "clear", "polymer": "pet", "tint_thickness": 0.0004, "thin_wall": True, "thickness": 0.0004, "wear": 0.3})
    cmd("material_procedural", name="cap_plastic", plastic={"color": [0.8, 0.79, 0.75], "finish": "translucent", "polymer": "polycarbonate", "scatter_distance": 0.006})
    cmd("material_procedural", name="note_paper", paper={"color": [0.8, 0.78, 0.72], "wear": 0.3})


def props():
    turned("glass", tumbler(0.036, 0.031, 0.105, 0.0025, 0.012), [-0.17, -0.06, 0.0], "clear_glass")
    turned("mug", mug(0.04, 0.092, 0.004, 0.008), [-0.06, 0.08, 0.0], "glazed_mug")
    cmd("sweep", name="handle", preset="circle", radius=0.0065, segments=16, fillet_radius=0.011, fillet_segments=10,
        waypoints=[[-0.036, 0.0, 0.074], [-0.066, 0.0, 0.07], [-0.068, 0.0, 0.026], [-0.036, 0.0, 0.022]], up=[0.0, 1.0, 0.0])
    cmd("transform", name="handle", location=[-0.06, 0.08, 0.0])
    cmd("assign_material", name="handle", material="glazed_mug")
    cmd("add_primitive", type="cube", name="box", size=1.0, location=[0.11, 0.12, 0.03])
    cmd("transform", name="box", scale=[0.15, 0.1, 0.06])
    cmd("apply_transform", name="box", scale=True)
    cmd("bevel", name="box", width=0.003, segments=3, angle=30.0)
    cmd("add_primitive", type="cube", name="lid", size=1.0, location=[0.11, 0.12, 0.069])
    cmd("transform", name="lid", scale=[0.153, 0.103, 0.018])
    cmd("apply_transform", name="lid", scale=True)
    cmd("bevel", name="lid", width=0.004, segments=3, angle=30.0)
    for name in ("box", "lid"):
        cmd("assign_material", name=name, material="red_paint")
    turned("shaker", shaker(0.022, 0.09), [0.08, -0.07, 0.0], "chrome")
    turned("bottle", bottle(0.032, 0.13, 0.012, 0.185), [0.23, 0.02, 0.0], "bottle_plastic")
    cmd("add_primitive", type="cylinder", name="cap", radius=0.0145, depth=0.024, segments=48, location=[0.23, 0.02, 0.197])
    cmd("bevel", name="cap", width=0.0015, segments=2, angle=30.0)
    cmd("assign_material", name="cap", material="cap_plastic")
    cmd("add_primitive", type="cube", name="note", size=1.0, location=[-0.15, -0.07, 0.0004], rotation=[0.0, 0.0, 12.0])
    cmd("transform", name="note", scale=[0.11, 0.075, 0.0008])
    cmd("apply_transform", name="note", scale=True)
    cmd("assign_material", name="note", material="note_paper")


def softbox(name, location, heading, strength):
    """A tall strip softbox, an emitting card the height of the set, whose reflection runs down the sides of upright glossy props."""
    cmd("add_primitive", type="plane", name=name, size=1.0, location=location, rotation=[90.0, 0.0, heading])
    cmd("transform", name=name, scale=[0.22, 0.9, 1.0])
    material = f"{name}_light"
    cmd("add_material", name=material, base_color=[0.0, 0.0, 0.0], roughness=1.0, emission_color=[1.0, 0.98, 0.95], emission_strength=strength)
    cmd("assign_material", name=name, material=material)


def lights():
    cmd("set_world", color=[0.03, 0.03, 0.032], strength=1.0)
    cmd("add_light", type="area", name="key", location=[-0.75, -0.55, 0.75], energy=8.0, size=0.45, color=[1.0, 0.97, 0.93])
    cmd("look_at", name="key", point=[0.0, 0.03, 0.05])
    softbox("strip_left", [-0.6, -0.25, 0.25], 112.0, 24.0)
    softbox("strip_right", [0.55, -0.3, 0.25], -120.0, 10.0)
    cmd("add_light", type="area", name="rim", location=[0.7, 0.55, 0.6], energy=22.0, size=0.6, color=[0.95, 0.97, 1.0])
    cmd("look_at", name="rim", point=[0.05, 0.0, 0.08])
    cmd("add_light", type="area", name="fill", location=[0.9, -0.9, 0.35], energy=5.0, size=1.4, color=[1.0, 1.0, 1.0])
    cmd("look_at", name="fill", point=[0.0, 0.0, 0.05])
    cmd("add_light", type="area", name="top", location=[0.0, 0.1, 1.1], energy=7.0, size=1.2, color=[1.0, 0.99, 0.97])
    cmd("look_at", name="top", point=[0.0, 0.05, 0.0])
    cmd("add_camera", name="eye", location=[0.02, -0.92, 0.3], target=[0.04, 0.03, 0.07], lens=55.0)
    cmd("camera_setup", name="eye", fstop=8.0, focus_object="shaker", exposure=0.0, view_transform="AgX", look="base_contrast")


def main():
    global HANDLER
    os.makedirs(OUT, exist_ok=True)
    HANDLER = Handler(OUT, allow_python=False, desktop=False)
    cmd("new_scene")
    backdrop()
    materials()
    props()
    lights()
    cmd("save_blend", path="product-still-life.blend")
    final = cmd("render_final", **PROFILE.shot("still-life.png", "eye"))
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"profile": PROFILE.name, "render": {key: final[key] for key in ("samples", "device") if key in final}, "commands": LOG}, handle, indent=1)


if __name__ == "__main__":
    main()
