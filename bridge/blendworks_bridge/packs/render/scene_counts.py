"""Objects, instances and triangles the evaluated scene holds, the way the renderer sees them."""

import bpy

INSTANCING_PARENTS = ("VERTS", "FACES")


def mesh_triangles(mesh):
    return max(len(mesh.loops) - 2 * len(mesh.polygons), 0)


def rendered(instance):
    if instance.is_instance:
        return True
    parent = instance.object.original.parent
    return parent is None or parent.instance_type not in INSTANCING_PARENTS


def evaluated_counts(depsgraph=None):
    depsgraph = depsgraph or bpy.context.evaluated_depsgraph_get()
    scene = depsgraph.scene_eval
    per_data = {}
    instances = 0
    triangles = 0
    for instance in depsgraph.object_instances:
        if instance.is_instance:
            instances += 1
        evaluated = instance.object
        if evaluated.type != "MESH" or evaluated.data is None or not rendered(instance):
            continue
        key = evaluated.data.as_pointer()
        if key not in per_data:
            per_data[key] = mesh_triangles(evaluated.data)
        triangles += per_data[key]
    return {"objects": len(scene.objects), "instances": instances, "triangles": triangles}


def scene_counts():
    bpy.context.view_layer.update()
    return evaluated_counts()
