import bpy
import numpy

from blendworks_bridge.packs.materials.product_optics import ROUGHNESS_CLASSES

VARIANTS = [
    ("glass", {}),
    ("glass", {"finish": "frosted"}),
    ("glass", {"glass": "green", "thin_wall": True}),
    ("glass", {"glass": "low_iron"}),
    ("ceramic", {}),
    ("ceramic", {"glaze": "matte", "glaze_tint": [0.3, 0.5, 0.7]}),
    ("plastic", {}),
    ("plastic", {"finish": "matte", "polymer": "polycarbonate"}),
    ("plastic", {"finish": "translucent", "polymer": "pet", "color": [0.7, 0.7, 0.68]}),
    ("plastic", {"finish": "clear", "polymer": "pet", "color": [0.7, 0.85, 0.9], "thin_wall": True}),
    ("plastic", {"finish": "clear", "polymer": "polycarbonate", "color": [0.9, 0.9, 0.9]}),
    ("paint", {}),
    ("paint", {"finish": "satin", "color": [0.5, 0.4, 0.05]}),
    ("metal", {"metal": "chrome"}),
    ("metal", {"metal": "stainless", "finish": "brushed"}),
    ("metal", {"metal": "aluminium", "finish": "brushed"}),
    ("metal", {"metal": "aluminium", "finish": "anodised"}),
    ("metal", {"metal": "copper", "finish": "satin"}),
    ("metal", {"metal": "iron", "finish": "satin"}),
    ("leather", {}),
    ("rubber", {}),
    ("paper", {}),
]
CLASSES = {
    "glass": lambda p: "frosted" if p.get("finish") == "frosted" else "mirror",
    "ceramic": lambda p: "matte" if p.get("glaze") == "matte" else "mirror",
    "plastic": lambda p: {"matte": "matte", "translucent": "glossy", "clear": "mirror"}.get(p.get("finish"), "glossy"),
    "paint": lambda p: "glossy",
    "metal": lambda p: "mirror" if p.get("finish", "polished") in ("polished", "anodised") else "satin",
    "leather": lambda p: "matte",
    "rubber": lambda p: "rough",
    "paper": lambda p: "rough",
}
SWATCH = 32


def roughness_class(family, params):
    return CLASSES[family](params)


def channel(name, size):
    """The middle half of the baked image, inside the plane's one UV island."""
    pixels = numpy.array(bpy.data.images[name].pixels[:], dtype=numpy.float64).reshape(size, size, 4)[..., :3]
    return pixels[size // 4 : -size // 4, size // 4 : -size // 4]


def bake_swatch(bridge, material, channels, size=SWATCH, obj="Swatch"):
    if obj not in bpy.data.objects:
        bridge.ok("add_primitive", type="plane", name=obj, size=0.2)
        bridge.ok("uv_smart_project", name=obj)
    bridge.ok("assign_material", name=obj, material=material)
    bridge.ok("bake", names=[obj], channels=channels, size=size, overwrite=True, samples={key: 1 for key in channels}, prefix="Swatch",
              device="cpu", margin=0, float_buffer=True, time_limit=600.0)
    baked = {key: channel(f"Swatch_{key}", size) for key in channels}
    if "base_color" in baked and not bpy.data.images["Swatch_base_color"].is_float:
        baked["base_color"] = linear(baked["base_color"])
    return baked


def linear(encoded):
    return numpy.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4)
