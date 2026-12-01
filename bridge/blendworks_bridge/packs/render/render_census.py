"""What a render holds: triangles, instances and estimated memory per contributor, and the images its materials load."""

from .scene_counts import mesh_triangles, rendered
from .limits_render import BYTES_PER_INSTANCE, BYTES_PER_TRIANGLE

CONTRIBUTORS = 10
MEBIBYTE = 1024 * 1024
RENDER_CHANNELS = 4
FLOAT_CHANNEL_BYTES = 4
BYTE_CHANNEL_BYTES = 1


def contributor_of(instance):
    if instance.is_instance and instance.parent is not None:
        return instance.parent.original.name
    return instance.object.original.name


def geometry_census(depsgraph):
    per_data = {}
    found = {}
    for instance in depsgraph.object_instances:
        evaluated = instance.object
        if evaluated.type != "MESH" or evaluated.data is None or not rendered(instance):
            continue
        name = contributor_of(instance)
        entry = found.setdefault(name, {"name": name, "triangles": 0, "stored_triangles": 0, "instances": 0})
        key = evaluated.data.as_pointer()
        if key not in per_data:
            per_data[key] = mesh_triangles(evaluated.data)
            entry["stored_triangles"] += per_data[key]
        entry["triangles"] += per_data[key]
        entry["instances"] += 1 if instance.is_instance else 0
    for entry in found.values():
        entry["memory_mb"] = round((entry["stored_triangles"] * BYTES_PER_TRIANGLE.plain() + entry["instances"] * BYTES_PER_INSTANCE.plain()) / MEBIBYTE, 2)
    return found


def image_bytes(image):
    width, height = image.size[:]
    return int(width) * int(height) * RENDER_CHANNELS * (FLOAT_CHANNEL_BYTES if image.is_float else BYTE_CHANNEL_BYTES)


def material_images(materials):
    seen = {}
    for material in materials:
        for image in images_in(material.node_tree if material is not None else None, set()):
            seen[image.name] = image
    return seen


def images_in(tree, visited):
    if tree is None or tree.as_pointer() in visited:
        return []
    visited.add(tree.as_pointer())
    found = []
    for node in tree.nodes:
        image = getattr(node, "image", None)
        if image is not None and node.bl_idname in ("ShaderNodeTexImage", "ShaderNodeTexEnvironment"):
            found.append(image)
        if node.bl_idname == "ShaderNodeGroup":
            found.extend(images_in(node.node_tree, visited))
    return found


def budget_report(depsgraph, materials, triangle_budget, memory_budget):
    contributors = geometry_census(depsgraph)
    images = material_images(materials)
    image_memory = sum(image_bytes(image) for image in images.values())
    triangles = sum(entry["triangles"] for entry in contributors.values())
    stored = sum(entry["stored_triangles"] for entry in contributors.values())
    instances = sum(entry["instances"] for entry in contributors.values())
    geometry_memory = sum(entry["memory_mb"] for entry in contributors.values()) * MEBIBYTE
    largest = sorted(contributors.values(), key=lambda entry: (-entry["memory_mb"], -entry["triangles"], entry["name"]))[:CONTRIBUTORS]
    memory = geometry_memory + image_memory
    return {
        "triangles": triangles,
        "stored_triangles": stored,
        "instances": instances,
        "triangle_budget": int(triangle_budget),
        "memory_mb": round(memory / MEBIBYTE, 1),
        "image_memory_mb": round(image_memory / MEBIBYTE, 1),
        "memory_budget_mb": round(memory_budget / MEBIBYTE, 1),
        "largest": largest,
        "over_triangles": stored > triangle_budget,
        "over_memory": memory > memory_budget,
    }
