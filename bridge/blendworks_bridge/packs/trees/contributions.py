"""Tree contributions to the core: instanced crowns kept or realized for an export and tree skeletons as glTF extras, and realized crowns for level-of-detail builds."""

import contextlib

from ...core import hooks
from ...core.gltf_extras import add_skeleton_extras
from ..modelling.lod_sources import LOD_PREPARATIONS
from .tree_instances import crown_modifier, crowns_realized
from .tree_skeleton import PROPERTY, plain


def keeps_instances(file_format, args, objects):
    return file_format == "glb" and args.get("instances", True) and args["apply_modifiers"] and any(crown_modifier(obj) is not None for obj in objects)


@contextlib.contextmanager
def crowns_for_export(objects, file_format, args, kept):
    with crowns_realized([] if keeps_instances(file_format, args, objects) else objects) as names:
        yield {"realized_crowns": names} if names else {}


def instance_arguments(args, objects):
    return {"export_gn_mesh": True, "export_gpu_instances": True} if keeps_instances("glb", args, objects) else {}


def skeleton_report(result, path, objects, args, kept):
    skeletons = add_skeleton_extras(path, objects, PROPERTY, plain)
    if skeletons:
        result["skeletons"] = skeletons


hooks.EXPORT_PREPARATIONS.add(20, crowns_for_export)
hooks.GLB_ARGUMENTS.add(10, instance_arguments)
hooks.GLB_FINISH.add(10, skeleton_report)
LOD_PREPARATIONS.add(10, crowns_realized)
