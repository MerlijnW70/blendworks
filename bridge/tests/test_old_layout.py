import importlib
import json
import os
import pickle
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from autosave_helpers import folder, saving
from harness import Bridge, run

from blendworks_bridge.core import commands, handler
from blendworks_bridge.core.workspace import Workspace
from blendworks_bridge.packs.terrain import kernel_loader
from blendworks_bridge.packs.terrain.commands import erode

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "autosave_flat_layout")
SAVED = ("autosave.json", "journal-2.jsonl")


def write_snapshot_scene(bridge, path):
    bridge.ok("add_primitive", type="cube", name="Old", location=[0.0, 0.0, 0.5])
    bridge.ok("add_material", name="stone", base_color=[0.4, 0.38, 0.35])
    bridge.ok("assign_material", name="Old", material="stone")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, compress=True)
    bridge.ok("new_scene")


def test_an_autosave_written_before_the_packs_layout_recovers(bridge):
    session = saving(bridge, seconds=3600.0)
    os.makedirs(folder(session), exist_ok=True)
    for name in SAVED:
        shutil.copy(os.path.join(FIXTURE, name), os.path.join(folder(session), name))
    write_snapshot_scene(bridge, os.path.join(folder(session), "autosave-2.blend"))
    result = Bridge(session.workspace, autosave_seconds=3600.0).ok("recover")
    assert result["restored"] is True and result["snapshot"]["reason"] == "flat layout", result
    assert result["replayed"]["requests"] == 2 and "not_replayed" not in result, result
    assert sorted(obj.name for obj in bpy.data.objects) == ["Later", "Old"]
    assert tuple(round(value, 6) for value in bpy.data.objects["Later"].location) == (2.0, 0.0, 0.5)
    assert bpy.data.objects["Old"].active_material.name == "stone"


def test_old_module_paths_import_as_the_moved_modules(bridge):
    assert importlib.import_module("blendworks_bridge.handler") is handler
    assert importlib.import_module("blendworks_bridge.commands.erode") is erode
    assert importlib.import_module("blendworks_bridge.terrain_core") is kernel_loader
    with open(commands.OLD_PATHS, encoding="utf-8") as handle:
        aliases = json.load(handle)
    assert len(aliases) > 400 and "commands" in aliases
    for old, new in aliases.items():
        assert importlib.import_module(f"blendworks_bridge.{old}") is importlib.import_module(f"blendworks_bridge.{new}"), old


def test_an_object_pickled_before_the_packs_layout_loads(bridge):
    with open(os.path.join(FIXTURE, "workspace.pickle"), "rb") as handle:
        loaded = pickle.load(handle)
    assert isinstance(loaded, Workspace) and loaded.root == "/workspace"


run(globals())
