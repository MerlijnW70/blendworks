"""Writes the measured absorption of glass materials into a .glb as exact KHR_materials_volume attenuation."""

import math

from ...core.gltf_extras import read_glb, write_glb
from .procedural import OPTICS_PROPERTY

VOLUME = "KHR_materials_volume"


def absorbing_materials(objects):
    found = {}
    for obj in objects:
        for slot in getattr(obj, "material_slots", []):
            material = slot.material
            if material is not None and OPTICS_PROPERTY in material:
                found[material.name] = [float(value) for value in material[OPTICS_PROPERTY]]
    return found


def attenuation(coefficients):
    """glTF attenuation for coefficients in 1/m: white light keeps colour c after distance d, so -ln(c) / d is each
    coefficient; d is the distance at which the most absorbed channel falls to 1/e."""
    largest = max(coefficients)
    if largest <= 0.0:
        return None
    distance = 1.0 / largest
    return {"attenuationColor": [math.exp(-value * distance) for value in coefficients], "attenuationDistance": distance}


def add_absorption(path, objects):
    """Replace the exporter's volume attenuation, read from the Cycles absorption node whose colour means something else,
    with the exact one from the measured coefficients; returns the materials written."""
    wanted = absorbing_materials(objects)
    if not wanted:
        return []
    document, rest = read_glb(path)
    written = []
    for material in document.get("materials", []):
        coefficients = wanted.get(material.get("name"))
        volume = material.get("extensions", {}).get(VOLUME)
        if coefficients is None or volume is None:
            continue
        volume.pop("attenuationColor", None)
        volume.pop("attenuationDistance", None)
        exact = attenuation(coefficients)
        if exact is not None:
            volume.update(exact)
        written.append(material["name"])
    if written:
        write_glb(path, document, rest)
    return sorted(written)
