import hashlib
import os

import bpy

from crown_helpers import grow

SKELETON = {"format": "blendworks.skeleton", "version": 1, "columns": ["x", "y", "z"], "nodes": [[0.0, 0.0, 0.0], [0.0, 0.0, 1.0]]}


def glass(bridge):
    bridge.ok("add_primitive", type="cube", name="Solid")
    bridge.ok("material_procedural", name="Bronze", glass={"glass": "bronze"})
    bridge.ok("assign_material", name="Solid", material="Bronze")
    return {"glass.glb": bridge.ok("export", path="glass.glb", names=["Solid"])}


def skinned(bridge):
    bridge.ok("add_primitive", type="cube", name="Body", size=0.5, location=[0.0, 0.0, 0.5])
    bridge.ok("armature_create", name="Rig", bones=[{"name": "Root", "head": [0, 0, 0], "tail": [0, 0, 0.5]}, {"name": "Arm", "head": [0, 0, 0.5], "tail": [0, 0, 1], "parent": "Root"}])
    bridge.ok("skin_bind", meshes=["Body"], armature="Rig")
    keys = [{"frame": 1, "value": [0, 0, 0]}, {"frame": 11, "value": [45, 0, 0]}]
    bridge.ok("clip_keys", clip="bend", object="Rig", bone="Arm", channel="rotation", keys=keys, interpolation="linear")
    bpy.data.objects["Body"]["blendworks_skeleton"] = SKELETON
    return {path: bridge.ok("export", path=path, names=["Body"], **extra) for path, extra in (("skin.glb", {}), ("skin_actions.glb", {"animation": "actions"}))}


def crowns(bridge):
    grow(bridge)
    bridge.ok("material_procedural", name="Leaf", leaf={"cutout": True})
    bridge.ok("tree_leaves", name="Grown", leaves_name="Crown", material="Leaf", seed=2)
    return {path: bridge.ok("export", path=path, names=["Crown"], **extra) for path, extra in (("crown.glb", {}), ("crown_flat.glb", {"instances": False}), ("crown.obj", {}))}


def exported(bridge):
    replies = {}
    for scene in (glass, skinned, crowns):
        bridge.ok("new_scene")
        replies.update(scene(bridge))
    found = {}
    for path, reply in sorted(replies.items()):
        with open(os.path.join(bridge.workspace, path), "rb") as handle:
            found[path] = {"sha256": hashlib.sha256(handle.read()).hexdigest(), "reply": {key: value for key, value in reply.items() if key != "path"}}
    return found
