"""The check before a final render: broken geometry, transforms, UVs, shader size, displacement and hidden objects, and the budgets."""

import hashlib
import math

import bpy
import numpy

from . import render_census
from .limits_render import DISPLACEMENT_SHARE, RENDER_MEMORY, RENDER_TRIANGLES, SHADER_NODES
from ...core.errors import BridgeError

REFUSE = "refuse"
REPORT = "report"
OFF = "off"
MODES = (REFUSE, REPORT, OFF)
ERROR = "error"
WARNING = "warning"
CODES = {
    "non_finite_geometry": ERROR,
    "degenerate_geometry": WARNING,
    "singular_transform": ERROR,
    "missing_uv": ERROR,
    "shader_complexity": WARNING,
    "unsafe_displacement": ERROR,
    "hidden_but_rendered": WARNING,
    "over_triangle_budget": WARNING,
    "over_memory_budget": WARNING,
}
GEOMETRY_TYPES = ("MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME")
RAYS = ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter", "visible_shadow")
SINGULAR_DETERMINANT = 1e-12
DEGENERATE_AREA = 1e-14
NAMED = 5
KEPT_CHECKS = 4096
CHECKED = {}
TRUE_DISPLACEMENT = ("DISPLACEMENT", "BOTH")
TEXTURE_PREFIX = "ShaderNodeTex"


class GateRefused(BridgeError):
    def __init__(self, findings):
        codes = ", ".join(sorted({found["code"] for found in findings}))
        details = "; ".join(f"{found['code']}: {found['message']} ({', '.join(found['objects'])})" for found in findings[:NAMED])
        super().__init__("bad_args", f"the render check refused the scene ({codes}): {details}; fix the scene, or render with checks report")
        self.findings = findings


def finding(code, objects, message):
    names = sorted(objects)
    return {"code": code, "severity": CODES[code], "objects": names[:NAMED], "count": len(names), "message": message}


def mesh_health(mesh):
    points = numpy.empty(len(mesh.vertices) * 3, dtype=numpy.float32)
    mesh.vertices.foreach_get("co", points)
    key = (len(mesh.vertices), len(mesh.polygons), len(mesh.loops), hashlib.blake2b(points.tobytes(), digest_size=16).digest())
    known = CHECKED.get(key)
    if known is not None:
        return known
    finite = bool(numpy.isfinite(points).all())
    flat = 0
    if finite and len(mesh.polygons):
        areas = numpy.empty(len(mesh.polygons), dtype=numpy.float32)
        mesh.polygons.foreach_get("area", areas)
        flat = int((areas <= DEGENERATE_AREA).sum())
    if len(CHECKED) >= KEPT_CHECKS:
        CHECKED.pop(next(iter(CHECKED)))
    CHECKED[key] = (finite, flat)
    return finite, flat


def geometry_findings(depsgraph):
    broken, degenerate = set(), {}
    for evaluated in depsgraph.objects:
        if evaluated.type != "MESH" or evaluated.data is None or not len(evaluated.data.vertices):
            continue
        finite, flat = mesh_health(evaluated.data)
        if not finite:
            broken.add(evaluated.original.name)
        elif flat:
            degenerate[evaluated.original.name] = flat
    found = []
    if broken:
        found.append(finding("non_finite_geometry", broken, "vertices with NaN or infinite coordinates"))
    if degenerate:
        found.append(finding("degenerate_geometry", degenerate, f"{sum(degenerate.values())} faces of zero area"))
    return found


def transform_findings(objects):
    singular = set()
    for obj in objects:
        matrix = numpy.array(obj.matrix_world, dtype=numpy.float64)
        if not numpy.isfinite(matrix).all() or abs(numpy.linalg.det(matrix[:3, :3])) < SINGULAR_DETERMINANT:
            singular.add(obj.name)
    return [finding("singular_transform", singular, "a world transform that is not finite or flattens the object to zero size")] if singular else []


def node_count(tree, seen=None):
    seen = set() if seen is None else seen
    if tree is None or tree.as_pointer() in seen:
        return 0
    seen.add(tree.as_pointer())
    return sum(1 + (node_count(node.node_tree, seen) if node.bl_idname == "ShaderNodeGroup" else 0) for node in tree.nodes)


def node_reads_uv(node):
    used = any(output.is_linked for output in node.outputs)
    kind = node.bl_idname
    if kind == "ShaderNodeUVMap":
        return used
    if kind == "ShaderNodeTexCoord":
        return node.outputs["UV"].is_linked
    if kind == "ShaderNodeTexImage":
        return used and node.image is not None and not node.inputs["Vector"].is_linked
    if kind == "ShaderNodeNormalMap":
        return used and node.space == "TANGENT"
    if kind == "ShaderNodeTangent":
        return used and node.direction_type == "UV_MAP"
    return False


def reads_uv(tree, seen=None):
    seen = set() if seen is None else seen
    if tree is None or tree.as_pointer() in seen:
        return False
    seen.add(tree.as_pointer())
    return any(node_reads_uv(node) or (node.bl_idname == "ShaderNodeGroup" and reads_uv(node.node_tree, seen)) for node in tree.nodes)


def displacement_reach(material):
    tree = material.node_tree
    if tree is None or material.displacement_method not in TRUE_DISPLACEMENT:
        return 0.0
    reach = 0.0
    for output in tree.nodes:
        if output.bl_idname != "ShaderNodeOutputMaterial" or not output.inputs["Displacement"].is_linked:
            continue
        source = output.inputs["Displacement"].links[0].from_node
        if source.bl_idname != "ShaderNodeDisplacement" or source.inputs["Scale"].is_linked:
            continue
        scale = float(source.inputs["Scale"].default_value)
        if not math.isfinite(scale):
            return math.inf
        if not unit_height(source.inputs["Height"]):
            continue
        middle = float(source.inputs["Midlevel"].default_value)
        reach = max(reach, abs(float(source.inputs["Scale"].default_value)) * max(abs(middle), abs(1.0 - middle)))
    return reach


def unit_height(socket):
    if not socket.is_linked:
        return True
    return socket.links[0].from_node.bl_idname.startswith(TEXTURE_PREFIX)


def material_users(objects):
    uses = {}
    for obj in objects:
        for slot in obj.material_slots:
            if slot.material is not None:
                uses.setdefault(slot.material.name, (slot.material, []))[1].append(obj)
    return uses


def displaced_too_far(reach, obj):
    size = max(obj.dimensions) if obj.type == "MESH" else 0.0
    return not math.isfinite(reach) or (reach > 0.0 and size > 0.0 and reach > DISPLACEMENT_SHARE.plain() * size)


def material_findings(objects):
    heavy, missing, unsafe = {}, set(), set()
    for name, (material, users) in material_users(objects).items():
        if not material.use_nodes:
            continue
        count = node_count(material.node_tree)
        if count > SHADER_NODES.plain():
            heavy[name] = count
        if reads_uv(material.node_tree):
            missing.update(obj.name for obj in users if obj.type == "MESH" and not obj.data.uv_layers)
        reach = displacement_reach(material)
        unsafe.update(obj.name for obj in users if displaced_too_far(reach, obj))
    found = []
    if missing:
        found.append(finding("missing_uv", missing, "materials read UV coordinates but the meshes have no UV map"))
    if heavy:
        found.append(finding("shader_complexity", heavy, f"materials with more than {SHADER_NODES.plain()} nodes (largest {max(heavy.values())})"))
    if unsafe:
        found.append(finding("unsafe_displacement", unsafe, f"true displacement moves the surface more than {DISPLACEMENT_SHARE.plain():g} of the object's size"))
    return found


def hidden_findings(objects, view_layer):
    hidden = set()
    for obj in objects:
        if not any(getattr(obj, ray, True) for ray in RAYS):
            hidden.add(obj.name)
    return [finding("hidden_but_rendered", hidden, "objects no ray can see that the renderer still loads")] if hidden else []


def budget_findings(report):
    found = []
    largest = [entry["name"] for entry in report["largest"]]
    if report["over_triangles"]:
        found.append(finding("over_triangle_budget", largest, f"{report['stored_triangles']} stored triangles, budget {report['triangle_budget']}"))
    if report["over_memory"]:
        found.append(finding("over_memory_budget", largest, f"about {report['memory_mb']} MiB, budget {report['memory_budget_mb']} MiB"))
    return found


def inspect(scene, view_layer):
    view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects = [obj for obj in scene.objects if obj.type in GEOMETRY_TYPES and not obj.hide_render]
    materials = {slot.material for obj in objects for slot in obj.material_slots if slot.material is not None}
    report = render_census.budget_report(depsgraph, materials, RENDER_TRIANGLES.plain(), RENDER_MEMORY.plain())
    findings = geometry_findings(depsgraph) + transform_findings(objects) + material_findings(objects) + hidden_findings(objects, view_layer)
    return {"findings": findings + budget_findings(report), "budget": report}


def check(scene, view_layer, mode=REFUSE):
    if mode == OFF:
        return None
    result = inspect(scene, view_layer)
    errors = [found for found in result["findings"] if found["severity"] == ERROR]
    if mode == REFUSE and errors:
        raise GateRefused(errors)
    result["mode"] = mode
    return result


def report_lines(checked):
    budget = checked["budget"]
    lines = [f"render check ({checked['mode']}): {budget['stored_triangles']} of {budget['triangle_budget']} stored triangles ({budget['triangles']} rendered), {budget['instances']} instances, "
             f"about {budget['memory_mb']} of {budget['memory_budget_mb']} MiB ({budget['image_memory_mb']} MiB images)"]
    lines += [f"  {entry['name']}: {entry['stored_triangles']} stored and {entry['triangles']} rendered triangles, {entry['instances']} instances, {entry['memory_mb']} MiB"
              for entry in budget["largest"]]
    lines += [f"  {found['severity']} {found['code']}: {found['message']} ({', '.join(found['objects'])})" for found in checked["findings"]]
    return lines


def print_report(checked):
    if checked is not None:
        print("\n".join(report_lines(checked)), flush=True)
