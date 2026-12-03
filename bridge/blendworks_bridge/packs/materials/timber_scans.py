import json
import os

import bpy
import numpy

from .timber_figure import polar, vec

LIBRARY_TEXTURES = os.path.join("library", "texture")
ACROSS_SOURCE = "across the grain the scan runs with the radius plus the arc around the pith, so a flat-sawn face shows the scan's cathedrals and a quarter-sawn face its rings as straight stripes"
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "timber_scans.json"), encoding="utf-8") as handle:
    REGISTRY = json.load(handle)
SCAN_SOURCE = REGISTRY["source"]
SCANS = REGISTRY["species"]
BARK_SCANS = REGISTRY["bark"]
RADIAL_SCANS = REGISTRY["radial"]
SCAN_CHOICES = ("auto", "radial", "none")
SCAN_CONTRAST = (min(entry["contrast"] for entry in SCANS.values()), max(entry["contrast"] for entry in SCANS.values()))
STATS_PROPERTY = "scan_mean"
STAMP_PROPERTY = "scan_file_stamp"
MAPS = {"diffuse": "Diffuse", "rough": "Rough", "height": "Displacement"}


def scan_entry(species_name, wanted="auto"):
    return (RADIAL_SCANS if wanted == "radial" else SCANS).get(species_name)


def scan_folder(root, scan_id):
    return os.path.join(root, LIBRARY_TEXTURES, scan_id)


def cached_maps(root, scan_id):
    folder = scan_folder(root, scan_id)
    licence = os.path.join(folder, "LICENSE.json")
    if not os.path.isfile(licence):
        return None
    with open(licence, encoding="utf-8") as handle:
        listing = json.load(handle).get("maps", {})
    maps = {}
    for key, name in MAPS.items():
        if listing.get(name) and os.path.isfile(os.path.join(folder, listing[name])):
            maps[key] = os.path.join(folder, listing[name])
    return maps if "diffuse" in maps else None


def scan_for(root, species_name, wanted="auto"):
    entry = scan_entry(species_name, wanted)
    if wanted == "none" or entry is None or root is None:
        return None, ("procedural" if entry is None else "off")
    maps = cached_maps(root, entry["id"])
    if maps is None:
        return None, f"{species_name} scan {entry['id']} unavailable: procedural fallback (the library fetches it on demand; it could not, offline or refused)"
    return dict(entry, maps=maps), entry["id"]


def file_stamp(path):
    try:
        found = os.stat(path)
    except OSError:
        return ""
    return f"{found.st_size}:{found.st_mtime_ns}"


def loaded_image(path, colour):
    image = bpy.data.images.load(path, check_existing=True)
    stamp = file_stamp(path)
    if image.get(STAMP_PROPERTY) != stamp:
        image.reload()
        if STATS_PROPERTY in image:
            del image[STATS_PROPERTY]
        image[STAMP_PROPERTY] = stamp
    image.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    return image


def scan_stamp(root, species_name, wanted="auto"):
    scan, _ = scan_for(root, species_name, wanted)
    return "" if scan is None else file_stamp(scan["maps"]["diffuse"])


def mean_of(image, luminance):
    if STATS_PROPERTY in image:
        return float(image[STATS_PROPERTY])
    pixels = numpy.empty(image.size[0] * image.size[1] * image.channels, dtype=numpy.float32)
    image.pixels.foreach_get(pixels)
    rows = pixels.reshape(-1, image.channels)[:, :3].astype(float)
    if image.colorspace_settings.name == "sRGB" and not image.is_float:
        rows = numpy.where(rows <= 0.04045, rows / 12.92, ((rows + 0.055) / 1.055) ** 2.4)
    value = float((rows @ numpy.array([0.2126, 0.7152, 0.0722])).mean()) if luminance else float(rows[:, 0].mean())
    image[STATS_PROPERTY] = max(value, 1e-4)
    return image[STATS_PROPERTY]


def scan_vector(graph, along, u, v, shift, entry):
    radius, angle = polar(graph, u, v)
    lengthwise = graph.math("DIVIDE", graph.math("ADD", along, shift), entry["size"])
    across = graph.math("DIVIDE", graph.math("MULTIPLY_ADD", shift, 0.0137, graph.math("MULTIPLY_ADD", angle, radius, radius)), entry["size"])
    return vec(graph, lengthwise, across, 0.0) if entry["grain"] == "x" else vec(graph, across, lengthwise, 0.0)


def sampled(graph, image, vector):
    return graph.node("ShaderNodeTexImage", {"Vector": vector}, image=image, interpolation="Linear", extension="REPEAT")


def scan_structure(graph, along, u, v, shift, entry):
    vector = scan_vector(graph, along, u, v, shift, entry)
    diffuse = loaded_image(entry["maps"]["diffuse"], True)
    texel = sampled(graph, diffuse, vector)
    luminance = graph.node("ShaderNodeRGBToBW", {"Color": texel.outputs["Color"]}).outputs["Val"]
    out = {"tone": graph.math("DIVIDE", luminance, mean_of(diffuse, True))}
    if "rough" in entry["maps"]:
        rough = loaded_image(entry["maps"]["rough"], False)
        out["roughness"] = graph.math("DIVIDE", sampled(graph, rough, vector).outputs["Color"], mean_of(rough, False))
    if "height" in entry["maps"]:
        height = loaded_image(entry["maps"]["height"], False)
        out["height"] = graph.math("SUBTRACT", sampled(graph, height, vector).outputs["Color"], mean_of(height, False))
    return out
