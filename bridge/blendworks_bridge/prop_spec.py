"""The judge spec a built prop must pass: its size from the family ranges, origin at the base, closed parts, a triangle budget and UVs."""

from .prop_standards import TYPES

SIZE_SLACK = 0.002


def size_range(bounds):
    low, high = bounds
    return [round(max(low - SIZE_SLACK, 0.0), 4), round(high + SIZE_SLACK, 4)]


def asset_spec(name, kind, plan, triangles, materials):
    budget = TYPES[kind]["triangles"]
    spec = {
        "name": f"{name} ({kind})",
        "format": "glb",
        "size": {axis: size_range(plan.extent[axis]) for axis in ("x", "y", "z") if axis in plan.extent},
        "origin": "bottom-centre",
        "manifold": True,
        "triangles": {"max": budget},
        "uv": {"required": True, "maxOverlap": 0.01},
        "parts": {"maxFloating": 0, "tolerance": 0.001},
        "views": ["front", "three-quarter"],
    }
    if materials:
        spec["materials"] = {"min": 1, "max": materials}
    return spec
