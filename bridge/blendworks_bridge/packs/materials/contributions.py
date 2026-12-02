"""Materials contributions to the core: measured absorption written into exported glTF files, and material details for scene inspection, and rock relief for final renders."""

from ...core import hooks
from ..render.render_details import RENDER_DETAILS
from .gltf_optics import add_absorption
from .materials_info import material_summary
from .rock_relief import RenderDetail


def absorption_report(result, path, objects, args, kept):
    absorbing = add_absorption(path, objects)
    if absorbing:
        result["absorbing_materials"] = absorbing


hooks.GLB_FINISH.add(20, absorption_report)
hooks.MATERIAL_DETAILS.add(10, material_summary)
RENDER_DETAILS.add(10, RenderDetail)
