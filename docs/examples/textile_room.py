import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge import Handler

import scene_profile

PROFILE = scene_profile.load("textile-room")
OUT = PROFILE.out
SPACING = PROFILE.choose(0.045, 0.02)
CURTAIN_SPACING = PROFILE.choose(0.05, 0.022)
HANDLER = None
LOG = []
CONTACT = {}
WALL_Y = 2.2
WINDOW = (-1.7, -0.3, 0.85, 2.15)


def cmd(name, /, **args):
    started = time.perf_counter()
    reply = HANDLER.handle({"cmd": name, "args": args})
    if not reply["ok"]:
        raise RuntimeError(f"{name}: {reply['error']['message']}")
    LOG.append({"cmd": name, "seconds": round(time.perf_counter() - started, 3)})
    if name == "cloth_item":
        result = reply["result"]
        CONTACT[result["name"]] = {key: result[key] for key in ("min_clearance", "collider_gap", "contact_offset", "energy", "energy_threshold")}
    print(f"ok {name} {LOG[-1]['seconds']} s", flush=True)
    return reply["result"]


def box(name, centre, size, material, bevel=0.004):
    cmd("add_primitive", type="cube", name=name, size=1.0, location=centre)
    cmd("transform", name=name, scale=size)
    cmd("apply_transform", name=name, scale=True)
    if bevel > 0.0:
        cmd("bevel", name=name, width=bevel, segments=2, angle=30.0)
    cmd("assign_material", name=name, material=material)


def materials():
    cmd("material_procedural", name="oak", wood={"ring_density": 70.0, "light_color": [0.3, 0.17, 0.08], "dark_color": [0.14, 0.07, 0.03]})
    cmd("material_procedural", name="floorboards", wood={"ring_density": 40.0, "light_color": [0.36, 0.24, 0.13], "dark_color": [0.18, 0.11, 0.05], "roughness": 0.55})
    cmd("material_procedural", name="lawn", grass_ground={})
    cmd("add_material", name="plaster", base_color=[0.72, 0.69, 0.63], roughness=0.92)
    cmd("add_material", name="painted_wood", base_color=[0.8, 0.79, 0.75], roughness=0.45)
    cmd("add_material", name="iron", base_color=[0.05, 0.05, 0.05], roughness=0.4, metallic=1.0)
    cmd("material_procedural", name="table_linen", fabric={"fabric": "linen", "coordinates": "uv", "color": [0.78, 0.75, 0.68], "age": 0.4})
    cmd("material_procedural", name="curtain_linen", fabric={"fabric": "linen", "coordinates": "uv", "color": [0.46, 0.52, 0.42], "age": 0.45, "light": [0.0, 1.0, 0.3]})
    cmd("material_procedural", name="velvet_rust", fabric={"fabric": "velvet", "coordinates": "uv", "color": [0.32, 0.1, 0.05], "age": 0.4})
    cmd("material_procedural", name="ticking", fabric={"fabric": "cotton", "coordinates": "uv", "color": [0.72, 0.7, 0.64], "pattern": "stripes",
                                                       "pattern_color": [0.08, 0.12, 0.25], "pattern_scale": 0.025, "age": 0.35})
    cmd("material_procedural", name="fleece_throw", fabric={"fabric": "fleece", "coordinates": "uv", "color": [0.5, 0.36, 0.22], "age": 0.5})
    cmd("material_procedural", name="wool_rug", fabric={"fabric": "wool", "weave": "pile", "coordinates": "uv", "threads": 500.0, "color": [0.36, 0.2, 0.13],
                                                        "pattern": "stripes", "pattern_color": [0.07, 0.08, 0.13], "pattern_scale": 0.35, "age": 0.45})


def room():
    """Floor, a back wall with a window opening, a side wall, the window frame and a sill."""
    left, right, sill, head = WINDOW
    box("floor", [0.0, 0.0, -0.01], [7.0, 7.0, 0.02], "floorboards", bevel=0.0)
    box("wall_left_part", [(left - 3.5) / 2.0, WALL_Y, 1.4], [left + 3.5, 0.12, 2.8], "plaster", bevel=0.0)
    box("wall_right_part", [(right + 3.0) / 2.0, WALL_Y, 1.4], [3.0 - right, 0.12, 2.8], "plaster", bevel=0.0)
    box("wall_under", [(left + right) / 2.0, WALL_Y, sill / 2.0], [right - left, 0.12, sill], "plaster", bevel=0.0)
    box("wall_over", [(left + right) / 2.0, WALL_Y, (head + 2.8) / 2.0], [right - left, 0.12, 2.8 - head], "plaster", bevel=0.0)
    box("side_wall", [-3.5, 0.0, 1.4], [0.12, 4.6, 2.8], "plaster", bevel=0.0)
    box("ceiling", [0.0, 0.0, 2.86], [7.0, 4.6, 0.12], "plaster", bevel=0.0)
    box("garden", [0.0, 102.4, -0.05], [400.0, 200.0, 0.1], "lawn", bevel=0.0)
    box("sill", [(left + right) / 2.0, WALL_Y - 0.08, sill + 0.015], [right - left + 0.1, 0.2, 0.03], "painted_wood")
    for index, (x, width) in enumerate(((left + 0.025, 0.05), (right - 0.025, 0.05), ((left + right) / 2.0, 0.04))):
        box(f"window_post{index}", [x, WALL_Y, (sill + head) / 2.0], [width, 0.06, head - sill], "painted_wood")
    box("window_rail", [(left + right) / 2.0, WALL_Y, (sill + head) / 2.0 + 0.2], [right - left, 0.06, 0.04], "painted_wood")


def furniture():
    """A dining table and a chair from the prop families, the chair turned to the table, and a bench by the window."""
    cmd("prop_family", family="furniture/table", name="table", seed=2, dimensions={"length": 1.6, "width": 0.9}, location=[0.2, 0.4, 0.0])
    cmd("prop_family", family="furniture/chair", name="chair", seed=4, location=[0.75, -0.42, 0.0])
    cmd("transform", name="chair", rotation=[0.0, 0.0, 168.0])
    box("bench", [-2.85, 1.85, 0.22], [1.0, 0.45, 0.44], "oak")


def textiles():
    common = {"seed": 3, "time_limit": 900.0}
    cmd("cloth_item", name="rug", rug={"location": [0.1, 0.35, 0.0], "size": "200x300", "rotation": 90.0, "colliders": ["floor"]},
        fabric="wool", material="wool_rug", spacing=SPACING * 2.0, age=0.45, **common)
    tablecloth = cmd("cloth_item", name="tablecloth", tablecloth={"table": "table"},
                     fabric="linen", material="table_linen", spacing=SPACING, age=0.4, **common)
    cmd("cloth_item", name="throw", throw={"location": [0.79, -0.63, 1.12], "heading": -12.0, "colliders": ["chair"]},
        fabric="fleece", material="fleece_throw", spacing=SPACING, age=0.5, seconds=12.0, **common)
    for index, (x, turn, fabric, material) in enumerate(((-3.15, 10.0, "velvet", "velvet_rust"), (-2.6, -8.0, "cotton", "ticking"))):
        cmd("cloth_item", name=f"cushion{index}", cushion={"location": [x, 1.98, 0.68], "rotation": [74.0, 0.0, turn], "colliders": ["bench", "wall_left_part"]},
            fabric=fabric, material=material, spacing=SPACING, age=0.4, seed=index + 1, time_limit=900.0)
    left, right, _, head = WINDOW
    rod_y, rod_z = WALL_Y - 0.14, head + 0.18
    for index, (start, end) in enumerate((([left - 0.45, rod_y, rod_z], [left + 0.1, rod_y, rod_z]), ([right - 0.1, rod_y, rod_z], [right + 0.45, rod_y, rod_z]))):
        wall = "wall_left_part" if index == 0 else "wall_right_part"
        cmd("cloth_item", name=f"curtain{index}", curtain={"start": start, "end": end, "wall": wall, "drop": "floor", "fullness": 2.4,
                                                            "colliders": ["floor", "sill", "wall_under", "window_post0", "window_post1", "bench", "cushion0", "cushion1"]},
            fabric="linen", material="curtain_linen", spacing=CURTAIN_SPACING, age=0.45, seed=index + 5, time_limit=900.0)
    for index in range(2):
        cmd("assign_material", name=f"curtain{index}_rod", material="iron")
    return tablecloth


def lights():
    cmd("sky", sun={"elevation": 34.0, "azimuth": 335.0})
    cmd("add_light", type="area", name="window_light", location=[(WINDOW[0] + WINDOW[1]) / 2.0, WALL_Y + 0.15, 1.5], energy=180.0, size=1.3, color=[0.93, 0.96, 1.0])
    cmd("look_at", name="window_light", point=[0.0, 0.0, 0.5])
    cmd("add_light", type="area", name="room_bounce", location=[2.5, -2.5, 2.6], energy=60.0, size=2.5, color=[1.0, 0.95, 0.88])
    cmd("look_at", name="room_bounce", point=[-0.5, 0.8, 0.6])
    cmd("add_camera", name="eye", location=[2.3, -2.7, 1.5], target=[-0.6, 0.85, 0.7], lens=30.0)
    cmd("camera_setup", name="eye", fstop=5.6, focus_object="tablecloth", exposure=0.0, view_transform="AgX", look="base_contrast")


def main():
    global HANDLER
    os.makedirs(OUT, exist_ok=True)
    HANDLER = Handler(OUT, allow_python=False, desktop=False)
    cmd("new_scene")
    materials()
    room()
    furniture()
    tablecloth = textiles()
    lights()
    cmd("save_blend", path="textile-room.blend")
    final = cmd("render_final", **PROFILE.shot("textile-room.png", "eye"))
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"profile": PROFILE.name, "tablecloth": {key: tablecloth[key] for key in ("product", "vertices", "energy", "cloth_seconds")},
                   "contact": CONTACT, "render": {key: final[key] for key in ("samples", "device") if key in final}, "commands": LOG}, handle, indent=1)


if __name__ == "__main__":
    main()
