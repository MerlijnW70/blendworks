import hashlib
import json
import os

import bpy

from ...core.commands import manifests

from .dataset_cameras import DatasetCamera, given_cameras, sampled_poses, subject_sphere
from .dataset_coco import coco, without_masks
from .dataset_files import write_json
from .dataset_frame import Outputs, render_frame
from .dataset_registry import Registry
from .dataset_scene import Heads, gather
from .dataset_variants import described, rebuildable, run, varied

FORMAT_VERSION = 1


def fingerprint(scene):
    digest = hashlib.sha256()
    for obj in sorted(scene.objects, key=lambda item: item.name):
        digest.update(obj.name.encode("utf-8"))
        digest.update(str([round(value, 6) for row in obj.matrix_world for value in row]).encode("ascii"))
        if obj.type == "MESH":
            digest.update(f"{len(obj.data.vertices)}:{len(obj.data.polygons)}".encode("ascii"))
    return "0x" + digest.hexdigest()[:16]


def tool_versions():
    return {"blender": bpy.app.version_string, "format": FORMAT_VERSION, "packs": {item["id"]: item["version"] for item in manifests()}}


def frame_cameras(ctx, args, rig, frames, seed):
    options = args["cameras"]
    if options["mode"] == "given":
        cameras = given_cameras(ctx.scene, options["names"])
        return [(lambda index=index: cameras[index % len(cameras)], None) for index in range(frames)]
    catalog = gather(ctx.scene, bpy.context.evaluated_depsgraph_get(), args.get("objects"))
    sphere = subject_sphere(catalog.labelled())
    poses = sampled_poses(options, sphere, frames, seed, args["width"], args["height"])
    return [(lambda pose=pose: rig.pose(pose, sphere[1]), pose) for pose in poses]


def render_variant(ctx, args, root, registry, variant, rig, frames_out):
    outputs = Outputs(root)
    seed = args["seed"] + variant * 7919
    for index, (place, pose) in enumerate(frame_cameras(ctx, args, rig, args["frames"], seed)):
        camera = place()
        record = render_frame(ctx, args, camera, registry, outputs, f"{variant:02d}_{index:05d}", seed * 100003 + index)
        record["variant"] = variant
        if pose is not None:
            record["camera"]["sampled"] = {"focal_mm": round(pose["focal"], 6), "distance": round(pose["distance"], 6), "framing_distance": round(pose["fit"], 6)}
        frames_out.append(record)


def run_dataset(ctx, args, root):
    os.makedirs(root, exist_ok=True)
    class_map = {pair["from"]: pair["to"] for pair in args.get("class_map", [])}
    registry = Registry(ctx.scene, class_map)
    frames, variants = [], []
    scene_print = fingerprint(ctx.scene)
    heads = {Heads(ctx.scene).of(ctx.scene.objects[name]) for name in args["objects"]} if args.get("objects") else {Heads(ctx.scene).of(obj) for obj in ctx.scene.objects}
    items = rebuildable(ctx.scene, heads) if args["variations"] else []
    with DatasetCamera(ctx.scene) as rig:
        render_variant(ctx, args, root, registry, 0, rig, frames)
        variants.append({"variant": 0, "rebuilt": []})
        baseline = {item.head: run(ctx, item, item.record) for item in items}
        try:
            for variant in range(1, args["variations"] + 1):
                rebuilt = []
                for item in items:
                    record = varied(item, baseline[item.head], args["seed"], variant)
                    run(ctx, item, record)
                    rebuilt.append(described(record, item))
                render_variant(ctx, args, root, registry, variant, rig, frames)
                variants.append({"variant": variant, "rebuilt": rebuilt})
        finally:
            for item in items:
                run(ctx, item, item.record)
    width, height = args["width"], args["height"]
    object_categories = registry.categories(registry.object_classes, registry.coarse_of)
    part_categories = registry.categories(registry.part_classes, {name: "part" for name in registry.part_classes})
    write_json(os.path.join(root, "coco_objects.json"), coco(frames, object_categories, "objects", width, height))
    write_json(os.path.join(root, "coco_parts.json"), coco(frames, part_categories, "parts", width, height))
    manifest = {"format": FORMAT_VERSION, "tool_versions": tool_versions(), "scene_fingerprint": scene_print, "seed": args["seed"],
                "inputs": json.loads(json.dumps({key: value for key, value in args.items() if key != "path"})),
                "classes": {"objects": object_categories, "parts": part_categories, "hierarchy": registry.hierarchy(),
                            "without_semantic_class": registry.semantics.report()}, "objects": registry.objects, "parts": registry.parts,
                "variants": variants, "frames": [without_masks(frame) for frame in frames],
                "conventions": {"depth": "metres along the camera's viewing axis (planar), inf where nothing is hit, float32 .npy",
                                "normals": "world-space unit normals of the first surface hit, float32 .npy",
                                "masks": "16-bit PNG ids: instances are object ids, classes are object class ids, parts are part ids; 0 is unlabelled",
                                "boxes": "[x0, y0, x1, y1] pixel extents of the mask, x1 and y1 exclusive",
                                "world_to_camera_opencv": "x right, y down, z forward; pixel = K @ (R @ X + t)",
                                "visible_fraction": "share of the camera-facing surface samples that the mask shows"}}
    write_json(os.path.join(root, "manifest.json"), manifest)
    rel = ctx.workspace.relative
    return {"folder": rel(root), "frames": len(frames), "variants": len(variants), "objects": len(registry.objects), "parts": len(registry.parts),
            "object_classes": [item["name"] for item in object_categories], "coarse_classes": sorted(registry.hierarchy()), "part_classes": [item["name"] for item in part_categories],
            "manifest": rel(os.path.join(root, "manifest.json")), "coco": {"objects": rel(os.path.join(root, "coco_objects.json")), "parts": rel(os.path.join(root, "coco_parts.json"))},
            "unlabelled_pixels": sum(frame["unlabelled"]["pixels"] for frame in frames), "scene_fingerprint": scene_print}
