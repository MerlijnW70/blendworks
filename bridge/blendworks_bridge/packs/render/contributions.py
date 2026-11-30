"""Render contributions to the core: the default world background of a new scene, and the floating origin around each command."""

from ...core import hooks
from . import floating_origin, world_background


def replaced_world(scene):
    replaced = world_background.describe(scene.world)
    return {"replaced": {"background": replaced["kind"], "world": replaced["world"]}}


def camera_relative(command, result):
    if command.policy.renders and isinstance(result, dict) and floating_origin.report():
        result["camera_relative"] = floating_origin.report()


hooks.NEW_SCENE.add(10, replaced_world)
hooks.SCENE_RESET.add(10, world_background.reset_default)
hooks.BEFORE_COMMAND.add(10, floating_origin.begin)
hooks.AFTER_COMMAND.add(10, camera_relative)
