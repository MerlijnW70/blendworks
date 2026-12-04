import bpy
import numpy

from blendworks_bridge.packs.segment.segment_native import iso_outline

SIZE = (640, 480)
VASE = [[0.0, 0.0], [0.18, 0.0], [0.26, 0.12], [0.28, 0.3], [0.2, 0.55], [0.09, 0.72], [0.08, 0.86], [0.12, 0.9], [0.0, 0.9]]
CUP = [[0.0, 0.0], [0.2, 0.0], [0.22, 0.04], [0.23, 0.5], [0.0, 0.5]]


def studio(bridge, busy):
    bridge.ok("set_world", color=[0.5, 0.5, 0.5], strength=0.6)
    bridge.ok("add_primitive", type="plane", name="Backdrop", size=8.0, location=[0.0, 1.2, 0.5], rotation=[90.0, 0.0, 0.0])
    if busy:
        bridge.ok("material_procedural", name="BusyBackdrop", marble={"scale": 0.3})
        bridge.ok("assign_material", name="Backdrop", material="BusyBackdrop")
    else:
        bridge.ok("add_material", name="PlainBackdrop", base_color=[0.75, 0.75, 0.72, 1.0], roughness=0.9)
        bridge.ok("assign_material", name="Backdrop", material="PlainBackdrop")
    bridge.ok("add_light", type="area", name="Key", location=[-1.5, -2.0, 2.5], target=[0.0, 0.0, 0.45], energy=400.0, size=1.5)
    bridge.ok("add_camera", name="Camera", location=[0.0, -3.2, 0.45], target=[0.0, 0.0, 0.45], lens=50.0)


def painted(bridge, name, colour, roughness=0.4):
    material = f"{name}Paint"
    bridge.ok("add_material", name=material, base_color=[*colour, 1.0], roughness=roughness)
    bridge.ok("assign_material", name=name, material=material)


def vase(bridge, name="Vase", location=(0.0, 0.0, 0.0), colour=(0.55, 0.12, 0.08)):
    bridge.ok("lathe", name=name, profile=VASE, location=list(location), segments=64)
    painted(bridge, name, colour)


def mug(bridge, name="Mug", handle_colour=(0.02, 0.02, 0.025)):
    bridge.ok("lathe", name=name, profile=CUP, location=[0.0, 0.0, 0.2], segments=64)
    painted(bridge, name, (0.85, 0.82, 0.7))
    bridge.ok("add_primitive", type="torus", name=f"{name}Handle", location=[0.3, 0.0, 0.45], rotation=[90.0, 0.0, 0.0], radius=0.14, minor_radius=0.02)
    painted(bridge, f"{name}Handle", handle_colour)


def ring(bridge, name="Ring"):
    bridge.ok("add_primitive", type="torus", name=name, location=[0.0, 0.0, 0.45], rotation=[90.0, 0.0, 0.0], radius=0.32, minor_radius=0.07)
    painted(bridge, name, (0.1, 0.3, 0.6))


def drawn_photo(bridge, name="drawn.png", size=96):
    rows, columns = numpy.mgrid[0:size, 0:size]
    disc = ((rows - size / 2) ** 2 + (columns - size / 2) ** 2) < (size / 4) ** 2
    rgba = numpy.ones((size, size, 4), dtype=numpy.float32)
    rgba[disc, :3] = (0.6, 0.1, 0.1)
    image = bpy.data.images.new("drawn_photo", size, size, alpha=True, float_buffer=False)
    try:
        image.pixels.foreach_set(rgba.ravel())
        image.filepath_raw = f"{bridge.workspace}/{name}"
        image.file_format = "PNG"
        image.save()
    finally:
        bpy.data.images.remove(image)
    return name


def pixels(path):
    image = bpy.data.images.load(path, check_existing=False)
    try:
        image.colorspace_settings.name = "Non-Color"
        width, height = image.size
        values = numpy.empty(width * height * 4, dtype=numpy.float32)
        image.pixels.foreach_get(values)
    finally:
        bpy.data.images.remove(image)
    return values.reshape(height, width, 4)[::-1]


def render_known(bridge, photo):
    common = {"width": SIZE[0], "height": SIZE[1], "samples": 16, "device": "cpu", "time_limit": 60.0, "light_paths": "product"}
    bridge.ok("render_final", path=photo, **common)
    bridge.ok("delete", names=["Backdrop"])
    bridge.ok("render_final", path="coverage.png", transparent=True, denoise=False, **common)
    coverage = pixels(f"{bridge.workspace}/coverage.png")[:, :, 3].astype(numpy.float64)
    return coverage


def reference_outline(coverage):
    mask = coverage > 0.5
    rows = numpy.flatnonzero(mask.any(axis=1))
    start = (int(rows[0]), int(numpy.flatnonzero(mask[rows[0]])[0]))
    return iso_outline(coverage, 0.5, start, 8 * mask.size)


def distances_to(points, reference):
    found = numpy.empty(len(points))
    for start in range(0, len(points), 512):
        chunk = points[start:start + 512]
        found[start:start + 512] = numpy.sqrt(((chunk[:, None, :] - reference[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
    return found


def ball(bridge, name="Ball", location=(0.55, 0.0, 0.45)):
    bridge.ok("add_primitive", type="sphere", name=name, location=list(location), radius=0.2)
    painted(bridge, name, (0.15, 0.45, 0.15))
