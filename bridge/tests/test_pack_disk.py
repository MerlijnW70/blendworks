"""Packed UV layouts kept on disk: a pack read back from the disk cache equals a fresh pack bit for bit."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run

from blendworks_bridge.packs.materials import pack_memory

SETTINGS = {"shared": True, "margin": 0.004, "rotate": False}


def layouts(names):
    return [pack_memory.layout(pack_memory.bpy.data.objects[name]) for name in names]


def attributes(names):
    return [sorted((attribute.name, attribute.domain, attribute.data_type) for attribute in pack_memory.bpy.data.objects[name].data.attributes) for name in names]


def parts(bridge, prefix):
    names = []
    for index, kind in enumerate(("cube", "plane", "cube")):
        name = f"{prefix}{index}"
        bridge.ok("add_primitive", type=kind, name=name, location=[3.0 * index, 0.0, 0.0])
        bridge.ok("uv_smart_project", name=name)
        names.append(name)
    return names


def packed_with(bridge, folder, prefix):
    pack_memory.PACKED.folder = folder
    pack_memory.PACKED.layouts.clear()
    names = parts(bridge, prefix)
    bridge.ok("uv_pack", names=names, **SETTINGS)
    return layouts(names), attributes(names)


def test_a_pack_from_the_disk_cache_equals_a_fresh_pack(bridge):
    kept = pack_memory.PACKED.folder
    try:
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            stored, stored_attributes = packed_with(bridge, pack_memory.Path(first), "A")
            files = sorted(os.listdir(first))
            assert files and all(name.endswith(".npz") for name in files), files
            recalled, recalled_attributes = packed_with(bridge, pack_memory.Path(first), "B")
            assert sorted(os.listdir(first)) == files
            fresh, fresh_attributes = packed_with(bridge, pack_memory.Path(second), "C")
            assert stored_attributes == recalled_attributes == fresh_attributes, (stored_attributes, recalled_attributes)
            assert sorted(os.listdir(second)) == files
            for one, two, three in zip(stored, recalled, fresh):
                assert one.dtype == two.dtype == three.dtype == numpy.float32
                assert numpy.array_equal(one, two) and numpy.array_equal(one, three)
    finally:
        pack_memory.PACKED.folder = kept
        pack_memory.PACKED.layouts.clear()


def test_the_cache_folder_follows_the_variable_and_the_blender_version(bridge):
    folder = pack_memory.cache_folder({"BLENDWORKS_CACHE": os.path.join("somewhere", "cache")})
    assert folder.parent == pack_memory.Path("somewhere", "cache", pack_memory.FOLDER)
    assert folder.name == pack_memory.bpy.app.version_string.replace(" ", "_")


run(globals())
