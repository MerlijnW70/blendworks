import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy
import numpy as np

LUMINANCE = np.array([0.2126, 0.7152, 0.0722])


def albedo_copy(material):
    copy = material.copy()
    tree = copy.node_tree
    shader = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
    output = next(node for node in tree.nodes if node.type == "OUTPUT_MATERIAL" and node.is_active_output)
    emission = tree.nodes.new("ShaderNodeEmission")
    source = shader.inputs["Base Color"]
    if source.is_linked:
        tree.links.new(source.links[0].from_socket, emission.inputs["Color"])
    else:
        emission.inputs["Color"].default_value = source.default_value
    tree.links.new(emission.outputs[0], output.inputs["Surface"])
    for link in list(output.inputs["Displacement"].links):
        tree.links.remove(link)
    return copy


def rendered(scene, pixels):
    scene.render.resolution_x = scene.render.resolution_y = pixels
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "OPEN_EXR"
    bpy.ops.render.render()
    path = os.path.join(tempfile.mkdtemp(), "albedo.exr")
    bpy.data.images["Render Result"].save_render(path)
    image = bpy.data.images.load(path, check_existing=False)
    values = np.array(image.pixels[:], dtype=float).reshape(pixels, pixels, 4)[::-1, :, :3]
    bpy.data.images.remove(image)
    return values


def albedo_image(name, centre, extent, pixels=96, normal=(0.0, 0.0, 1.0)):
    scene = bpy.context.scene
    obj = bpy.data.objects[name]
    hidden = {other.name: other.hide_render for other in scene.objects}
    for other in scene.objects:
        other.hide_render = other.name != name
    originals = [slot.material for slot in obj.material_slots]
    copies = [albedo_copy(material) for material in originals]
    for slot, copy in zip(obj.material_slots, copies):
        slot.material = copy
    camera_data = bpy.data.cameras.new("albedo_camera")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = extent
    camera = bpy.data.objects.new("albedo_camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = tuple(np.asarray(centre) + 0.5 * np.asarray(normal))
    camera.rotation_euler = (0.0, 0.0, 0.0) if normal[2] > 0.5 else camera.rotation_euler
    saved = (scene.camera, scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.device, scene.view_settings.view_transform)
    scene.camera, scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.device = camera, "CYCLES", 4, False, "CPU"
    try:
        return rendered(scene, pixels)
    finally:
        scene.camera, scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.device, _ = saved
        for slot, material in zip(obj.material_slots, originals):
            slot.material = material
        for copy in copies:
            bpy.data.materials.remove(copy)
        bpy.data.objects.remove(camera)
        bpy.data.cameras.remove(camera_data)
        for other in scene.objects:
            other.hide_render = hidden.get(other.name, False)


def cell_contrast(image, cell):
    luminance = image @ LUMINANCE
    rows, columns = luminance.shape[0] // cell, luminance.shape[1] // cell
    cells = luminance[: rows * cell, : columns * cell].reshape(rows, cell, columns, cell).mean(axis=(1, 3))
    return float(cells.std() / cells.mean())


def to_lab(rgb):
    matrix = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = matrix @ np.asarray(rgb, dtype=float) / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    return np.array([116.0 * f[1] - 16.0, 500.0 * (f[0] - f[1]), 200.0 * (f[1] - f[2])])


def board(bridge, name, species, cut="flat_sawn", along="x", seed=1, finish="raw", stain="none"):
    start, end = ([-0.15, 0.0, 0.01], [0.15, 0.0, 0.01]) if along == "x" else ([0.0, -0.15, 0.01], [0.0, 0.15, 0.01])
    bridge.ok("wood_stock", name=name, species=species, cut=cut, start=start, end=end, width=0.12, thickness=0.02, up=[0, 0, 1], seed=seed)
    return bridge.ok("wood_finish", names=[name], finish=finish, stain=stain)


CHECKER_SRGB = ((115, 82, 68), (194, 150, 130), (98, 122, 157), (87, 108, 67), (133, 128, 177), (103, 189, 170),
                (214, 126, 44), (80, 91, 166), (193, 90, 99), (94, 60, 108), (157, 188, 64), (224, 163, 46),
                (56, 61, 150), (70, 148, 73), (175, 54, 60), (231, 199, 31), (187, 86, 149), (8, 133, 161),
                (243, 243, 242), (200, 200, 200), (160, 160, 160), (122, 122, 121), (85, 85, 85), (52, 52, 52))
PATCH = 0.04
GAP = 0.005


def decode(value):
    value = value / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def display_to_lab(rgb):
    linear = np.array([channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4 for channel in rgb])
    return to_lab(linear)


def chart(bridge):
    for index, colour in enumerate(CHECKER_SRGB):
        row, column = divmod(index, 6)
        name = f"patch_{index:02d}"
        x = (column - 2.5) * (PATCH + GAP)
        z = 0.12 + (1.5 - row) * (PATCH + GAP)
        bridge.ok("add_primitive", type="plane", name=name, size=PATCH, location=[x, 0.0, z], rotation=[90.0, 0.0, 0.0])
        bridge.ok("add_material", name=f"paint_{index:02d}", base_color=[decode(channel) for channel in colour], roughness=1.0)
        material = bpy.data.materials[f"paint_{index:02d}"]
        shader = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        shader.inputs["Specular IOR Level"].default_value = 0.0
        bridge.ok("assign_material", name=name, material=f"paint_{index:02d}")
    return [f"patch_{index:02d}" for index in range(len(CHECKER_SRGB))]


def png_pixels(path):
    image = bpy.data.images.load(path, check_existing=False)
    width, height = image.size
    values = np.array(image.pixels[:], dtype=float).reshape(height, width, 4)[::-1, :, :3]
    bpy.data.images.remove(image)
    return values


def projected(camera, point):
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    view = world_to_camera_view(bpy.context.scene, camera, Vector(point))
    return view.x, 1.0 - view.y


def delta_e2000(first, second):
    l1, a1, b1 = first
    l2, a2, b2 = second
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    mean_c = (c1 + c2) / 2.0
    g = 0.5 * (1.0 - np.sqrt(mean_c ** 7 / (mean_c ** 7 + 25.0 ** 7)))
    a1p, a2p = a1 * (1.0 + g), a2 * (1.0 + g)
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p, h2p = np.degrees(np.arctan2(b1, a1p)) % 360.0, np.degrees(np.arctan2(b2, a2p)) % 360.0
    dl, dc = l2 - l1, c2p - c1p
    dh = h2p - h1p
    dh = dh - 360.0 if dh > 180.0 else dh + 360.0 if dh < -180.0 else dh
    dh_big = 2.0 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh / 2.0))
    mean_l, mean_cp = (l1 + l2) / 2.0, (c1p + c2p) / 2.0
    mean_h = (h1p + h2p) / 2.0 + (180.0 if abs(h1p - h2p) > 180.0 else 0.0)
    t = 1 - 0.17 * np.cos(np.radians(mean_h - 30)) + 0.24 * np.cos(np.radians(2 * mean_h)) + 0.32 * np.cos(np.radians(3 * mean_h + 6)) - 0.2 * np.cos(np.radians(4 * mean_h - 63))
    sl = 1 + 0.015 * (mean_l - 50) ** 2 / np.sqrt(20 + (mean_l - 50) ** 2)
    sc, sh = 1 + 0.045 * mean_cp, 1 + 0.015 * mean_cp * t
    rt = -2 * np.sqrt(mean_cp ** 7 / (mean_cp ** 7 + 25.0 ** 7)) * np.sin(np.radians(60 * np.exp(-(((mean_h - 275) / 25) ** 2))))
    return float(np.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dh_big / sh) ** 2 + rt * (dc / sc) * (dh_big / sh)))


def fake_scan(workspace, scan_id, pixels=128):
    folder = os.path.join(workspace, "library", "texture", scan_id)
    os.makedirs(folder, exist_ok=True)
    image = bpy.data.images.new(f"{scan_id}_diff", pixels, pixels)
    across = np.arange(pixels)
    stripes = 0.35 + 0.25 * (np.sin(across / pixels * 2.0 * np.pi * 16.0) > 0.0)
    grid = np.tile(stripes[None, :], (pixels, 1))
    image.pixels.foreach_set(np.dstack([grid, grid, grid, np.ones_like(grid)]).astype(np.float32).ravel())
    path = os.path.join(folder, f"{scan_id}_diff_1k.png")
    image.filepath_raw = path
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)
    with open(os.path.join(folder, "LICENSE.json"), "w", encoding="utf-8") as handle:
        handle.write('{"maps": {"Diffuse": "%s"}}' % os.path.basename(path))
