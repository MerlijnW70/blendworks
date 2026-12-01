"""Light-path and sampling budgets per scene kind, measured against a many-bounce, many-sample reference on each kind."""

import bpy

from . import render_kind

AUTO = "auto"
SCENE = "scene"
FULL = "full"
CHOICES = (AUTO, *render_kind.KINDS, FULL, SCENE)
FULL_BOUNCES = 32
BOUNCES = ("max_bounces", "diffuse_bounces", "glossy_bounces", "transmission_bounces")
SAMPLING = ("adaptive_threshold", "adaptive_min_samples")
FIREFLIES = ("sample_clamp_indirect", "blur_glossy")
CAUSTICS = ("caustics_reflective", "caustics_refractive")
BUDGETS = {
    render_kind.INTERIOR: {"max_bounces": 12, "diffuse_bounces": 6, "glossy_bounces": 4, "transmission_bounces": 8,
                           "adaptive_threshold": 0.01, "adaptive_min_samples": 0, "sample_clamp_indirect": 10.0, "blur_glossy": 0.0},
    render_kind.LANDSCAPE: {"max_bounces": 8, "diffuse_bounces": 3, "glossy_bounces": 3, "transmission_bounces": 8,
                            "adaptive_threshold": 0.03, "adaptive_min_samples": 0, "sample_clamp_indirect": 10.0, "blur_glossy": 0.0},
    render_kind.PRODUCT: {"max_bounces": 12, "diffuse_bounces": 4, "glossy_bounces": 4, "transmission_bounces": 12,
                          "adaptive_threshold": 0.03, "adaptive_min_samples": 0, "sample_clamp_indirect": 10.0, "blur_glossy": 0.0},
}
REFRACTIVE_NODES = ("ShaderNodeBsdfGlass", "ShaderNodeBsdfRefraction")


def full_budget():
    return {**{name: FULL_BOUNCES for name in BOUNCES}, "adaptive_threshold": 0.0, "adaptive_min_samples": 0,
            "sample_clamp_indirect": 0.0, "blur_glossy": 0.0}


def chosen_kind(scene, camera, choice):
    if choice == SCENE:
        return None
    if choice != AUTO:
        return choice
    return render_kind.scene_kind(scene, bpy.context.evaluated_depsgraph_get(), camera)


def transmissive(material):
    if material is None or not material.use_nodes or material.node_tree is None:
        return False
    for node in material.node_tree.nodes:
        if node.bl_idname in REFRACTIVE_NODES:
            return True
        weight = node.inputs.get("Transmission Weight") if node.bl_idname == "ShaderNodeBsdfPrincipled" else None
        if weight is not None and (weight.is_linked or weight.default_value > 0.0):
            return True
    return False


def has_refraction(scene):
    return any(transmissive(slot.material) for obj in scene.objects if not obj.hide_render for slot in obj.material_slots)


def apply(scope, scene, camera, choice, sampling_given):
    kind = chosen_kind(scene, camera, choice)
    cycles = scene.cycles
    if kind is None:
        return {"kind": None, **{name: getattr(cycles, name) for name in BOUNCES}}
    scope.keep(cycles, *BOUNCES, *FIREFLIES, *CAUSTICS, "use_light_tree")
    budget = BUDGETS.get(kind) or full_budget()
    for name in BOUNCES + FIREFLIES:
        setattr(cycles, name, budget[name])
    if not sampling_given and cycles.use_adaptive_sampling and kind != FULL:
        for name in SAMPLING:
            setattr(cycles, name, budget[name])
    cycles.max_bounces = max(cycles.max_bounces, cycles.volume_bounces)
    caustics = kind == FULL or has_refraction(scene)
    cycles.caustics_reflective = cycles.caustics_refractive = caustics
    cycles.use_light_tree = True
    report = {name: getattr(cycles, name) for name in BOUNCES + FIREFLIES}
    return {"kind": kind, **report, "caustics": caustics, "noise_threshold": round(cycles.adaptive_threshold, 4),
            "min_samples": cycles.adaptive_min_samples}
