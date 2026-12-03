import contextlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from crown_helpers import grow
from rig_helpers import hero

from blendworks_bridge.core import exporting, hooks
from blendworks_bridge.packs.liquids import liquid_world
from blendworks_bridge.packs.render import scene_probes
from blendworks_bridge.packs.render.render_outputs import SettingsScope
from blendworks_bridge.packs.sky.atmosphere_haze import DOMAIN_FLAG
from blendworks_bridge.packs.trees.tree_skeleton import PROPERTY

FAR = 150_000.0


@contextlib.contextmanager
def without(pack):
    saved = [(hook, list(hook.entries)) for hook in hooks.HOOKS]
    prefix = f"blendworks_bridge.packs.{pack}."
    for hook in hooks.HOOKS:
        hook.entries[:] = [entry for entry in hook.entries if not entry[1].__module__.startswith(prefix)]
    try:
        yield
    finally:
        for hook, entries in saved:
            hook.entries[:] = entries


def contributed_by(hook, pack):
    return [contribution for contribution in hook.contributions() if contribution.__module__.startswith(f"blendworks_bridge.packs.{pack}.")]


def test_every_hook_is_filled_by_the_packs_that_need_it_in_a_fixed_order(bridge):
    owners = {hook.name: sorted({contribution.__module__.split(".")[2] for contribution in hook.contributions()}) for hook in hooks.HOOKS}
    assert owners == {
        "export_companions": ["animation"], "export_skips": ["sky"], "export_preparations": ["animation", "trees"], "glb_arguments": ["trees"],
        "glb_finish": ["animation", "materials", "trees"], "new_scene": ["render"], "scene_reset": ["render"], "before_command": ["modelling", "render"],
        "after_command": ["cover", "modelling", "products", "render"], "material_details": ["materials"], "sky_objects": ["sky"], "wet_materials": ["sky"], "weather_removal": ["sky"],
        "atmosphere": ["sky"], "cloud_rendering": ["sky"], "illuminant": ["sky"], "liquid_rendering": ["liquids"], "occluders": ["cover"],
        "call_guards": ["modelling"], "error_detail": ["modelling"], "reply_extras": ["modelling"],
    }
    assert [contribution.__module__.split(".")[2] for contribution in hooks.GLB_FINISH.contributions()] == ["trees", "materials", "animation"]
    assert [contribution.__module__.split(".")[2] for contribution in hooks.EXPORT_PREPARATIONS.contributions()] == ["animation", "trees"]


def test_export_companions_preparations_and_the_rig_report_come_and_go_with_the_animation_pack(bridge):
    meshes, rig = hero(bridge)
    bridge.ok("animation_preset", armature=rig, preset="walk")
    result = bridge.ok("export", path="with.glb", names=meshes)
    assert rig in result["objects"] and result["armatures"] == [rig] and result["baked_constraints"] == []
    with without("animation"):
        assert not contributed_by(hooks.EXPORT_COMPANIONS, "animation") and not contributed_by(hooks.GLB_FINISH, "animation")
        alone = bridge.ok("export", path="without.glb", names=meshes)
    assert rig not in alone["objects"] and "armatures" not in alone and "baked_constraints" not in alone


def test_export_skips_leave_haze_domains_out_only_while_the_sky_pack_is_there(bridge):
    bridge.ok("add_primitive", type="cube", name="Box")
    bridge.ok("add_primitive", type="cube", name="Haze", location=[3.0, 0.0, 0.0])
    bpy.data.objects["Haze"][DOMAIN_FLAG] = True
    assert bridge.ok("export", path="sky.glb")["objects"] == ["Box"]
    with without("sky"):
        assert bridge.ok("export", path="bare.glb")["objects"] == ["Box", "Haze"]


def test_glb_finish_writes_tree_skeletons_only_while_the_trees_pack_is_there(bridge):
    grow(bridge)
    owner = next(obj.name for obj in bpy.data.objects if PROPERTY in obj.keys())
    assert bridge.ok("export", path="tree.glb", names=[owner])["skeletons"] == [owner]
    with without("trees"):
        assert "skeletons" not in bridge.ok("export", path="bare.glb", names=[owner])


def test_glb_arguments_and_crown_preparations_follow_the_trees_pack(bridge):
    grow(bridge)
    bridge.ok("material_procedural", name="Leaf", leaf={"cutout": True})
    bridge.ok("tree_leaves", name="Grown", leaves_name="Crown", material="Leaf", seed=2)
    crown = [bpy.data.objects["Crown"]]
    args = {"apply_modifiers": True, "yup": True}
    assert exporting.glb_arguments("crown.glb", args, None, crown)["export_gpu_instances"] is True
    assert bridge.ok("export", path="crown.obj", names=["Crown"])["realized_crowns"] == ["Crown"]
    with without("trees"):
        assert "export_gpu_instances" not in exporting.glb_arguments("crown.glb", args, None, crown)
        assert "realized_crowns" not in bridge.ok("export", path="bare.obj", names=["Crown"])


def test_new_scene_and_scene_reset_replace_the_world_only_while_the_render_pack_is_there(bridge):
    bpy.context.scene.world = bpy.data.worlds.new("Custom")
    result = bridge.ok("new_scene")
    assert "replaced" in result and bpy.context.scene.world.name != "Custom"
    bpy.context.scene.world = bpy.data.worlds.new("Custom")
    with without("render"):
        bare = bridge.ok("new_scene")
    assert "replaced" not in bare and bare["world"] == "Custom" and bpy.context.scene.world.name == "Custom"


def test_commands_report_the_camera_shift_only_while_the_render_pack_is_there(bridge):
    bridge.ok("add_primitive", type="cube", name="Far", location=[FAR + 0.3, -FAR + 0.6, 12.5])
    bridge.ok("add_camera", name="eye", location=[FAR, -FAR + 0.5, 13.0], target=[FAR + 0.3, -FAR + 0.6, 12.5])
    preview = dict(camera="eye", resolution=64, samples=1, device="cpu")
    assert bridge.ok("render_preview", **preview)["camera_relative"]
    with without("render"):
        assert not contributed_by(hooks.BEFORE_COMMAND, "render") and not contributed_by(hooks.AFTER_COMMAND, "render")
        assert "camera_relative" not in bridge.ok("render_preview", **preview)


def test_scene_info_carries_material_details_only_while_the_materials_pack_is_there(bridge):
    bridge.ok("add_primitive", type="cube", name="Box")
    bridge.ok("add_material", name="Paint", base_color=[0.8, 0.2, 0.1])
    bridge.ok("assign_material", name="Box", material="Paint")
    assert bridge.ok("scene_info", detail="full")["material_details"][0]["name"] == "Paint"
    with without("materials"):
        assert bridge.ok("scene_info", detail="full")["material_details"] == [{}]


def test_haze_light_and_weather_probes_come_from_the_sky_pack_and_fall_back_to_none_without_it(bridge):
    bridge.ok("add_primitive", type="cube", name="Hill", size=20.0)
    bridge.ok("sky", sun={"elevation": 40.0, "azimuth": 150.0})
    bridge.ok("atmosphere")
    scene = bpy.context.scene
    assert scene_probes.atmosphere().stored(scene)["method"] and scene_probes.illuminant(scene)["rgb"]
    with without("sky"):
        assert scene_probes.atmosphere().stored(scene) is None and scene_probes.illuminant(scene) is None
        assert scene_probes.clouds().report(scene) is None and scene_probes.remove_weather(scene) == []
        with scene_probes.clouds().final_form(scene) as form:
            assert form.active is False


def test_sky_objects_and_wet_materials_reach_the_liquids_only_while_the_sky_pack_is_there(bridge):
    bpy.data.materials.new("Stone")
    assert any(hook(bpy.data.materials["Stone"], liquid_world.WET_ATTRIBUTE, liquid_world.DEPTH_ATTRIBUTE) is not None for hook in hooks.WET_MATERIALS.contributions())
    bridge.ok("add_primitive", type="cube", name="Box")
    with without("sky"):
        assert hooks.WET_MATERIALS.contributions() == [] and hooks.SKY_OBJECTS.contributions() == []
        assert not any(owned(bpy.data.objects["Box"]) for owned in hooks.SKY_OBJECTS.contributions())


def test_liquid_render_settings_and_cover_occluders_follow_their_packs(bridge):
    scope = SettingsScope()
    try:
        assert scene_probes.configure_liquids(scope, bpy.context.scene) is None
        assert contributed_by(hooks.LIQUID_RENDERING, "liquids") and contributed_by(hooks.OCCLUDERS, "cover")
        with without("liquids"):
            assert hooks.LIQUID_RENDERING.contributions() == []
        bridge.ok("add_primitive", type="plane", name="Meadow", size=4.0)
        points, standing = scene_probes.occluders(bpy.data.objects["Meadow"], {"preset": "meadow"}, bpy.context.evaluated_depsgraph_get(), bpy.context.scene)
        assert len(points) == 4 and standing
        with without("cover"):
            try:
                scene_probes.occluders(bpy.data.objects["Meadow"], {"preset": "meadow"}, bpy.context.evaluated_depsgraph_get(), bpy.context.scene)
            except Exception as error:
                assert "needs the pack that grows ground cover" in str(error)
            else:
                raise AssertionError("occluders were predicted with no pack that grows ground cover")
    finally:
        scope.restore()


run(globals())
