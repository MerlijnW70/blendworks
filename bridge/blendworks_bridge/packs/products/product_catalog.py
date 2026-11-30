"""The product material presets as procedural presets: glass, ceramic, plastic, paint, metal, leather, rubber and paper."""

from ..materials.procedural import Preset
from .product_metals import metal, metal_schema
from .product_presets import ceramic, ceramic_schema, glass, glass_schema, paint, paint_schema, plastic, plastic_schema
from .product_soft import leather, leather_schema, paper, paper_schema, rubber, rubber_schema

PRODUCT_NAMES = ("glass", "ceramic", "plastic", "paint", "metal", "leather", "rubber", "paper")


def product_presets():
    return (
        Preset("glass", "Glass from measured soda-lime optics: clear, frosted or tinted, absorbing by thickness (Beer-Lambert), solid or thin-walled; exports with glTF transmission, volume and IOR.", 0.02, glass_schema(), glass),
        Preset("ceramic", "Glazed ceramic: a clear or coloured glass glaze over a diffuse fired body, glossy, satin or matte.", 0.02, ceramic_schema(), ceramic),
        Preset("plastic", "Plastic with a measured polymer index: glossy, matte or translucent.", 0.02, plastic_schema(), plastic),
        Preset("paint", "Paint under a clear coat, chipping at worn edges down to steel, aluminium or primer.", 0.02, paint_schema(), paint),
        Preset("metal", "Metal from measured complex indices (n, k) as F0 and edge tint: chrome, stainless steel, aluminium (brushed, anodised), copper, iron.", 0.02, metal_schema(), metal),
        Preset("leather", "Leather with a pebbled grain, darker creases and burnished worn edges.", 0.3, leather_schema(), leather),
        Preset("rubber", "Carbon-black rubber with a fine matte texture, rubbed smooth at worn edges.", 0.05, rubber_schema(), rubber),
        Preset("paper", "Paper with fibres along its machine direction and grimy handled edges.", 0.1, paper_schema(), paper),
    )
