"""Helpers the showcase scenes share: a command runner that raises on an error, world points of an object, the ground
height under a spot, and a weathered stone cut from a fractured cube."""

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


def stone(cmd, name, size, at, z, seed, yaw, wear, sink=0.0):
    """A boulder of the given size: the second largest cell of a fractured cube, scaled, chipped, abraded, noise displaced
    and set on the ground at `z`, lowered by `sink` times its height."""
    cmd("add_primitive", type="cube", name=name, size=1.0)
    cells = cmd("fracture", name=name, pieces=8, mode="voronoi", seed=seed, min_size=0.05)
    ranked = sorted(zip(cells["volumes"], cells["pieces"]), reverse=True)
    cmd("delete", names=[piece for _, piece in ranked if piece != ranked[1][1]])
    cmd("rename", name=ranked[1][1], new_name=name)
    cmd("set_origin", name=name, to="geometry_centre")
    have = cmd("scene_info", names=name)["objects"][0]["bounds"]["size"]
    cmd("transform", name=name, location=[0.0, 0.0, 0.0], scale=[w / h for w, h in zip(size, have)])
    cmd("apply_transform", name=name, location=True, scale=True)
    cmd("assign_material", name=name, material="granite")
    longest = max(size)
    edge = longest / wear["edge"]
    cmd("chip", name=name, count=wear["chips"], depth=wear["chip_depth"] * longest, seed=seed + 1)
    cmd("abrade", name=name, amount=0.0, edge_length=edge)
    cmd("abrade", name=name, amount=wear["abrade"], seed=seed + 10, edge_length=edge)
    cmd("noise_displace", name=name, amplitude=wear["noise"] * longest, scale=wear["noise_scale"] * longest, octaves=5, hurst=0.5, seed=seed + 2)
    cmd("shade_smooth", name=name, angle=35.0)
    cmd("set_origin", name=name, to="bottom_centre")
    cmd("transform", name=name, location=[at[0], at[1], z - sink * size[2]], rotation=[0.0, 0.0, yaw])
