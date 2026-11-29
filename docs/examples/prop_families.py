"""Builds a room corner furnished with one variant of every prop family, and a contact sheet of twelve seeded variants per family.

Run: blender -b --factory-startup --python docs/examples/prop_families.py -- <out dir> [--profile smoke|final] [--sheets]
The room corner renders as room-corner.png. --sheets (or BLENDWORKS_PROP_SHEETS=1) adds sheet-<family>-<type>.png for
the eleven families; the final profile renders them too."""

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

SHEETS = "--sheets" in sys.argv or os.environ.get("BLENDWORKS_PROP_SHEETS") == "1"
if "--sheets" in sys.argv:
    sys.argv.remove("--sheets")
PROFILE = scene_profile.load("prop-families")
OUT = PROFILE.out
FAMILIES = ["furniture/chair", "furniture/table", "furniture/stool", "furniture/shelf", "container/bottle", "container/jar", "container/crate",
            "container/bucket", "tool/hammer", "tool/screwdriver", "tool/wrench"]
SHEET_SEEDS = range(1, 13)
SHEET_VIEW = [0.25, -1.0, 0.65]
ELEVATION = math.atan2(SHEET_VIEW[2], math.hypot(SHEET_VIEW[0], SHEET_VIEW[1]))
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


def extent(result):
    """Width, depth and height of a built prop from its parts' bounds."""
    info = cmd("scene_info", names=f"{result['name']}_*", limit=1000)
    low = [min(entry["bounds"]["min"][axis] for entry in info["objects"]) for axis in range(3)]
    high = [max(entry["bounds"]["max"][axis] for entry in info["objects"]) for axis in range(3)]
    return [high[axis] - low[axis] for axis in range(3)]


def prop(kind, name, seed, location, heading=0.0, **extra):
    result = cmd("prop_family", family=kind, name=name, seed=seed, location=location, **extra)
    if heading:
        cmd("transform", name=name, rotation=[0.0, 0.0, heading])
    return result


FLOOR = {"left": -1.8, "right": 2.2, "front": -1.8, "back": 1.7, "board": 0.14, "thickness": 0.02}


def floor_board(name, x0, x1, y, material):
    """One floor board with eased edges, its top at the floor level, its grain along its length."""
    width, thickness = FLOOR["board"], FLOOR["thickness"]
    cmd("add_primitive", type="cube", name=name, size=1.0, location=[(x0 + x1) / 2.0, y, -thickness / 2.0])
    cmd("transform", name=name, scale=[x1 - x0 - 0.002, width - 0.002, thickness])
    cmd("apply_transform", name=name, scale=True)
    cmd("bevel", name=name, width=0.0015, segments=2, angle=30.0)
    cmd("uv_smart_project", name=name)
    cmd("assign_material", name=name, material=material)


def floor():
    """A floor of boards laid lengthwise, with end joints staggered row by row and three boards' worth of grain."""
    for index, (light, dark) in enumerate((([0.33, 0.21, 0.11], [0.15, 0.085, 0.04]), ([0.3, 0.18, 0.09], [0.14, 0.075, 0.035]),
                                           ([0.36, 0.23, 0.13], [0.17, 0.1, 0.05]))):
        cmd("material_procedural", name=f"floor_wood_{index}", wood={"light_color": light, "dark_color": dark, "grain": "x", "ring_density": 22.0 + 6.0 * index,
                                                                     "ring_distortion": 11.0 + 3.0 * index, "roughness": 0.55, "seed": 7 + 13 * index})
    rows = int(round((FLOOR["back"] - FLOOR["front"]) / FLOOR["board"]))
    span = FLOOR["right"] - FLOOR["left"]
    for row in range(rows):
        y = FLOOR["front"] + FLOOR["board"] * (row + 0.5)
        joint = FLOOR["left"] + span * (0.25 + 0.5 * ((row * 0.618034) % 1.0))
        for part, (x0, x1) in enumerate(((FLOOR["left"], joint), (joint, FLOOR["right"]))):
            floor_board(f"board_{row:02d}_{part}", x0, x1, y, f"floor_wood_{(row * 2 + part) % 3}")


def room():
    """Two plastered walls meeting over a boarded floor."""
    cmd("material_procedural", name="plaster", paint={"color": [0.42, 0.4, 0.36], "finish": "satin", "substrate": "primer", "wear": 0.15, "dust": 0.1})
    floor()
    cmd("add_primitive", type="cube", name="wall_back", size=1.0, location=[0.2, 1.75, 1.3])
    cmd("transform", name="wall_back", scale=[4.0, 0.1, 2.6])
    cmd("add_primitive", type="cube", name="wall_left", size=1.0, location=[-1.65, 0.2, 1.3])
    cmd("transform", name="wall_left", scale=[0.1, 4.0, 2.6])
    for name in ("wall_back", "wall_left"):
        cmd("apply_transform", name=name, scale=True)
        cmd("uv_smart_project", name=name)
        cmd("assign_material", name=name, material="plaster")


def furnish():
    """One variant of each family: the table and its chair, a stool, a bookcase against the wall, the crate and the bucket
    on the floor, glassware on the shelves and the tools on the table."""
    table = prop("furniture/table", "table", 2, [0.45, 0.75, 0.0], styles={"top": "planks", "leg": "square_tapered"})
    top = table["variant"]["dimensions"]["height"]
    prop("furniture/chair", "chair", 5, [0.25, 0.12, 0.0], 172.0)
    prop("furniture/stool", "stool", 4, [-0.95, -0.45, 0.0], 20.0)
    shelf = prop("furniture/shelf", "shelf", 3, [-0.85, 1.52, 0.0], styles={"plinth": "yes", "back": "panel"})
    height = shelf["variant"]["dimensions"]["height"]
    prop("container/crate", "crate", 1, [-1.25, 0.55, 0.0], 90.0)
    prop("container/bucket", "bucket", 6, [-0.5, 0.2, 0.0], 30.0)
    prop("container/jar", "jar", 2, [-1.05, 1.5, height])
    prop("container/bottle", "bottle", 7, [0.1, 0.85, top])
    prop("container/bottle", "bottle_2", 3, [0.24, 0.98, top], styles={"glass": "amber"})
    prop("tool/hammer", "hammer", 1, [0.55, 0.52, top], -20.0)
    prop("tool/screwdriver", "screwdriver", 2, [0.78, 0.8, top], 65.0)
    prop("tool/wrench", "wrench", 3, [0.5, 0.92, top], 10.0)


def lights_and_camera():
    cmd("set_world", color=[0.42, 0.45, 0.5], strength=0.12)
    cmd("add_light", type="area", name="window", location=[2.4, -0.6, 2.2], energy=260.0, size=1.6, color=[1.0, 0.95, 0.88])
    cmd("look_at", name="window", point=[-0.3, 0.8, 0.5])
    cmd("add_light", type="area", name="bounce", location=[-0.4, -2.2, 1.6], energy=40.0, size=2.5, color=[0.9, 0.95, 1.0])
    cmd("look_at", name="bounce", point=[-0.3, 0.8, 0.6])
    cmd("add_camera", name="eye", location=[1.7, -1.75, 1.4], target=[-0.35, 0.8, 0.55], lens=32.0)
    cmd("camera_setup", name="eye", fstop=11.0, focus_object="table", exposure=0.0, view_transform="AgX", look="base_contrast")


def view_basis():
    """Right and up directions of the sheet camera, which looks along -SHEET_VIEW."""
    norm = math.sqrt(sum(value * value for value in SHEET_VIEW))
    back = [value / norm for value in SHEET_VIEW]
    right = [-back[1], back[0], 0.0]
    length = math.hypot(right[0], right[1])
    right = [value / length for value in right]
    up = [right[1] * back[2] - right[2] * back[1], right[2] * back[0] - right[0] * back[2], right[0] * back[1] - right[1] * back[0]]
    return back, right, up


def layout(sizes, columns, label):
    """Cell centres of a grid with this many columns, and the corner points of every variant and its label."""
    tallest = max(size[2] for size in sizes)
    deepest = max(size[1] for size in sizes)
    cell_x = max(size[0] for size in sizes) * 1.25
    cell_y = max(deepest + label * 3.0, (tallest / math.tan(ELEVATION) + deepest + label * 2.0) * 1.1)
    rows = (len(sizes) + columns - 1) // columns
    cells, points = [], []
    for index, size in enumerate(sizes):
        column, row = index % columns, index // columns
        x, y = (column - (columns - 1) / 2.0) * cell_x, (row - (rows - 1) / 2.0) * cell_y
        cells.append((x, y))
        points += [(x + sx * size[0] / 2.0, y + sy * size[1] / 2.0, z) for sx in (-1, 1) for sy in (-1, 1) for z in (0.0, size[2])]
        points += [(x + sx * label * 2.5, y - deepest / 2.0 - label * 2.0, 0.0) for sx in (-1, 1)]
    return cells, points


def framing(points):
    """The orthographic scale and the aim point that fit the points into the frame with a margin."""
    _, right, up = view_basis()
    u = [sum(p[k] * right[k] for k in range(3)) for p in points]
    v = [sum(p[k] * up[k] for k in range(3)) for p in points]
    width, height = max(u) - min(u), max(v) - min(v)
    scale = max(width, height * PROFILE.width / PROFILE.height) * 1.1
    mid_u, mid_v = (max(u) + min(u)) / 2.0, (max(v) + min(v)) / 2.0
    centre = [right[k] * mid_u + up[k] * mid_v for k in range(3)]
    return scale, centre


def sheet(kind):
    """Twelve seeded variants of one family in a grid, each labelled with its seed, seen from the front and above through
    an orthographic camera fitted to the box of all variants and labels; the grid's column count is the one that fills
    the frame best, so small tools fill it as furniture does."""
    cmd("new_scene")
    built = [prop(kind, f"v{seed:02d}", seed, [0.0, 0.0, 0.0]) for seed in SHEET_SEEDS]
    sizes = [extent(result) for result in built]
    label = max(max(size[0] for size in sizes), max(size[1] for size in sizes)) * 0.06
    options = [(framing(layout(sizes, columns, label)[1]), columns) for columns in (2, 3, 4, 6)]
    (scale, centre), columns = min(options, key=lambda option: option[0][0])
    cells, _ = layout(sizes, columns, label)
    deepest = max(size[1] for size in sizes)
    for index, (result, (x, y)) in enumerate(zip(built, cells)):
        cmd("transform", name=result["name"], location=[x, y, 0.0])
        name = f"label_{index:02d}"
        cmd("text_object", name=name, text=f"seed {SHEET_SEEDS[index]}", size=label, align="centre")
        cmd("transform", name=name, location=[x, y - deepest / 2.0 - label * 2.0, 0.001])
    cmd("material_procedural", name="sheet_ground", paper={"color": [0.5, 0.5, 0.48], "roughness": 0.9})
    cmd("add_primitive", type="plane", name="ground", size=1.0, location=[centre[0], centre[1], 0.0])
    cmd("transform", name="ground", scale=[scale * 12.0, scale * 12.0, 1.0])
    cmd("assign_material", name="ground", material="sheet_ground")
    back, _, _ = view_basis()
    reach = scale * 4.0
    cmd("add_camera", name="sheet_eye", location=[centre[k] + back[k] * reach for k in range(3)], target=centre, orthographic_scale=scale)
    cmd("set_world", color=[0.5, 0.52, 0.55], strength=0.6)
    cmd("add_light", type="sun", name="sheet_sun", location=[0.0, 0.0, 5.0], energy=3.0, color=[1.0, 0.97, 0.92])
    cmd("look_at", name="sheet_sun", point=[-1.0, 2.0, -3.0])
    cmd("camera_setup", name="sheet_eye", exposure=0.0, view_transform="AgX", look="base_contrast")
    path = f"sheet-{kind.replace('/', '-')}.png"
    shot = PROFILE.shot(path, "sheet_eye")
    shot["samples"] = min(shot["samples"], 128)
    cmd("render_final", **shot)
    return path


def main():
    global HANDLER
    os.makedirs(OUT, exist_ok=True)
    HANDLER = Handler(OUT, allow_python=False, desktop=False)
    cmd("new_scene")
    room()
    furnish()
    lights_and_camera()
    cmd("save_blend", path="prop-families.blend")
    final = cmd("render_final", **PROFILE.shot("room-corner.png", "eye"))
    sheets = {}
    if SHEETS or PROFILE.name == "final":
        for kind in FAMILIES:
            sheets[kind] = sheet(kind)
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"profile": PROFILE.name, "render": {key: final[key] for key in ("samples", "device") if key in final}, "sheets": sheets,
                   "commands": LOG}, handle, indent=1)


if __name__ == "__main__":
    main()
