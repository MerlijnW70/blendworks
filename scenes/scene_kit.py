"""Helpers the showcase scenes share: a command runner that raises on an error, world points of an object, the ground
height under a spot, and a weathered stone cut from a jointed block."""

import json
import os

import bpy
import numpy


def runner(handler):
    def cmd(name, /, **args):
        reply = handler.handle({"cmd": name, "args": args})
        if not reply["ok"]:
            raise RuntimeError(f"{name}: {reply['error']['message']}")
        return reply["result"]

    return cmd


def points(name):
    obj = bpy.data.objects[name]
    return numpy.array([list(obj.matrix_world @ v.co) for v in obj.data.vertices])


def ground_at(h, x, y):
    return float(h[numpy.argmin(numpy.hypot(h[:, 0] - x, h[:, 1] - y)), 2])


def stone(cmd, name, size, at, z, seed, yaw, wear, sink=0.0, joints=True):
    """A stone of the given size, the way rock breaks and weathers: the block at the centre of a cube cut along three joint
    sets (fracture joints; without joints the cube itself, a slab between bedding planes), scaled to its size, broken
    across the joints (older breaks weathered, the last one fresh unless water wears it) and chipped, its edges and corners rounded by
    exposure up to the weathering radius (abrade radius), abraded in passes only when water moved it, its faces given the
    waviness of joints and a finer relief, and set on the ground at `z`, lowered by `sink` of its height."""
    cmd("add_primitive", type="cube", name=name, size=3.0 if joints else 1.0)
    if joints:
        cells = cmd("fracture", name=name, mode="joints", spacing=[1.0, 0.8, 0.6], pieces=400, seed=seed, min_size=0.1, unwrap=False)
        centre = int(numpy.argmin(numpy.linalg.norm(numpy.array(cells["centres"]), axis=1)))
        cmd("delete", names=[piece for index, piece in enumerate(cells["pieces"]) if index != centre])
        cmd("rename", name=cells["pieces"][centre], new_name=name)
    cmd("set_origin", name=name, to="geometry_centre")
    have = cmd("scene_info", names=name)["objects"][0]["bounds"]["size"]
    cmd("transform", name=name, location=[0.0, 0.0, 0.0], scale=[w / h for w, h in zip(size, have)])
    cmd("apply_transform", name=name, location=True, scale=True)
    cmd("assign_material", name=name, material=wear["material"])
    longest = max(size)
    edge = longest / wear["edge"]
    if wear["breaks"] > 1:
        cmd("chip", name=name, count=wear["breaks"] - 1, depth=wear["break_depth"] * longest, seed=seed + 3, unwrap=False)
        cmd("assign_material", name=name, material=wear["material"])
    if wear["breaks"]:
        cmd("chip", name=name, count=1, depth=wear["break_depth"] * longest, seed=seed + 4, unwrap=False)
    cmd("chip", name=name, count=wear["chips"], depth=wear["chip_depth"] * longest, seed=seed + 1, unwrap=False)
    passes = wear.get("passes", 0)
    if passes:
        cmd("assign_material", name=name, material=wear["material"])
    cmd("abrade", name=name, radius=wear["weathering"] * longest, edge_length=edge, seed=seed + 5, unwrap=passes == 0)
    for index in range(passes):
        cmd("abrade", name=name, amount=0.1, seed=seed + 10 + index, edge_length=edge, unwrap=index == passes - 1)
    cmd("noise_displace", name=name, amplitude=0.02 * longest, scale=0.5 * longest, octaves=2, hurst=0.6, seed=seed + 6)
    cmd("noise_displace", name=name, amplitude=wear["noise"] * longest, scale=wear["noise_scale"] * longest, octaves=5, hurst=0.5, seed=seed + 2)
    cmd("shade_smooth", name=name, angle=35.0)
    cmd("set_origin", name=name, to="bottom_centre")
    cmd("transform", name=name, location=[at[0], at[1], z - sink * size[2]], rotation=[0.0, 0.0, yaw])


def render_shots(cmd, profile, place, files, blend):
    cmd("save_blend", path=blend)
    shots = {shot["view"]: shot["camera"] for shot in place["shots"]}
    renders = {view: cmd("render_final", **profile.shot(path, shots[view])) for view, path in files.items() if view in shots}
    with open(os.path.join(profile.out, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"place": place, "renders": renders}, handle, indent=1, default=str)
    return renders
