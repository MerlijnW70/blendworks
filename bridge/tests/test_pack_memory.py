import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.materials import pack_memory


def layouts(names):
    return [pack_memory.layout(bpy.data.objects[name]) for name in names]


def parts(bridge, prefix):
    names = []
    for index, kind in enumerate(("cube", "plane", "cube")):
        name = f"{prefix}{index}"
        bridge.ok("add_primitive", type=kind, name=name, location=[3.0 * index, 0.0, 0.0])
        bridge.ok("uv_smart_project", name=name)
        names.append(name)
    return names


def test_identical_parts_pack_to_the_layout_a_fresh_pack_gives(bridge):
    first, second = parts(bridge, "A"), parts(bridge, "B")
    pack_memory.PACKED.layouts.clear()
    bridge.ok("uv_pack", names=first, shared=True, margin=0.004, rotate=False)
    assert len(pack_memory.PACKED.layouts) >= 1
    remembered = dict(pack_memory.PACKED.layouts)
    bridge.ok("uv_pack", names=second, shared=True, margin=0.004, rotate=False)
    assert dict(pack_memory.PACKED.layouts).keys() == remembered.keys()
    recalled = layouts(second)
    pack_memory.PACKED.layouts.clear()
    third = parts(bridge, "C")
    bridge.ok("uv_pack", names=third, shared=True, margin=0.004, rotate=False)
    for fresh, again, packed in zip(layouts(third), recalled, layouts(first)):
        assert numpy.array_equal(fresh, again) and numpy.array_equal(fresh, packed)


def test_a_different_part_is_packed_anew(bridge):
    names = parts(bridge, "D")
    pack_memory.PACKED.layouts.clear()
    bridge.ok("uv_pack", names=names, shared=True, margin=0.004, rotate=False)
    count = len(pack_memory.PACKED.layouts)
    bpy.data.objects["D1"].data.uv_layers.active.uv[0].vector = (0.123, 0.456)
    bridge.ok("uv_pack", names=names, shared=True, margin=0.004, rotate=False)
    assert len(pack_memory.PACKED.layouts) > count


run(globals())
