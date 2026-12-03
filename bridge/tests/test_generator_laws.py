import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.packs.modelling.laws import SOLID, broken_laws
from blendworks_bridge.packs.modelling.mesh_laws import mesh_laws
from blendworks_bridge.packs.products.wood_hardware import BOLTS, SCREWS

ADVISORY = ("non_degenerate",)


def unsound(names):
    found = {}
    for name in names:
        obj = bpy.data.objects[name]
        broken = [law for law in broken_laws(mesh_laws(obj.data), SOLID) if law not in ADVISORY]
        if broken:
            found[name] = broken
    return found


def frame(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="rail", species="oak", cut="quarter_sawn", start=[-0.5, 0, 0.1], end=[0.5, 0, 0.1], width=0.04, thickness=0.04, seed=1)
    bridge.ok("wood_stock", name="post", species="oak", cut="quarter_sawn", start=[-0.5, 0.04, 0.1], end=[0.5, 0.04, 0.1], width=0.04, thickness=0.04, seed=2)


def test_every_screw_and_bolt_is_a_closed_solid_before_and_after_assembly(bridge):
    frame(bridge)
    made = []
    for index, size in enumerate(SCREWS):
        for offset, kind in enumerate(("round", "countersunk")):
            name = f"screw_{index}_{kind}"
            bridge.ok("wood_fasten", name=name, kind="screw", parts=["rail", "post"], point=[-0.45 + index * 0.07 + offset * 0.035, -0.02, 0.1], direction=[0, 1, 0],
                      size=size, head=kind)
            made.append(name)
    for index, size in enumerate(BOLTS):
        name = f"bolt_{index}"
        bridge.ok("wood_fasten", name=name, kind="bolt", parts=["rail", "post"], point=[0.15 + index * 0.1, -0.02, 0.1], direction=[0, 1, 0], size=size)
        made += [name, f"{name}_washer", f"{name}_nut"]
    assert unsound(made) == {}
    assembled = bridge.ok("wood_assemble", name="frame", names=["rail", "post"])
    assert set(made) <= set(assembled["names"])
    assert unsound(made + ["rail", "post"]) == {}


def test_wedges_bark_and_woven_strands_are_closed_solids(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="seat", species="ash", cut="flat_sawn", start=[-0.2, 0, 0.3], end=[0.2, 0, 0.3], width=0.3, thickness=0.044, up=[0, 0, 1], seed=1)
    bridge.ok("wood_stock", name="leg", species="ash", cut="round", start=[0.02, 0.0, 0.0], end=[0.0, 0.0, 0.335], width=0.05, thickness=0.05, log_diameter=0.05, seed=2)
    bridge.ok("wood_joint", kind="tapered", host="seat", member="leg", end="end", diameter=0.026, through=True, wedge=True)
    assert unsound(["seat", "leg", "leg_bark", "leg_wedge"]) == {}


if __name__ == "__main__":
    run(globals())
