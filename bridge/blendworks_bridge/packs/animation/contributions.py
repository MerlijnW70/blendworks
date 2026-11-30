"""Animation contributions to the core: the rigs that deform exported meshes, baked constraints and unmuted clips, and the rig report."""

import contextlib

from ...core import hooks
from .bones import deforming_armatures
from .clips import unmuted_tracks
from .constraint_bake import baked_constraints


@contextlib.contextmanager
def clips_for_export(objects, file_format, args, kept):
    clips = file_format == "glb" and args.get("animation", "clips") == "clips"
    bake = clips and args.get("bake_constraints", True)
    with baked_constraints(objects, bake) as baked, unmuted_tracks(objects, clips):
        kept["baked_constraints"] = baked
        yield {}


def rig_report(result, path, objects, args, kept):
    rigs = sorted(obj.name for obj in objects if obj.type == "ARMATURE")
    if rigs:
        result["armatures"] = rigs
        result["options"]["animation"] = args.get("animation", "clips")
        result["baked_constraints"] = kept["baked_constraints"]


hooks.EXPORT_COMPANIONS.add(10, deforming_armatures)
hooks.EXPORT_PREPARATIONS.add(10, clips_for_export)
hooks.GLB_FINISH.add(30, rig_report)
