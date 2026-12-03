import json
import os

import bpy
import numpy

from ...core.errors import failed

BANDS_PROPERTY = "dispersion_bands"
DISPERSIVE_NODES = ("ShaderNodeBsdfGlass", "ShaderNodeBsdfRefraction")
SPECTRAL_SOURCE = ("a path tracer that picks a wavelength band anew at every refraction loses the band's light at each interface; "
                   "rendering the whole image once per band, with every dispersive material at that band's index, and summing the "
                   "images weighted by the band's sRGB response keeps the light and separates the colours where paths split")


def dispersive_materials():
    found = []
    for material in bpy.data.materials:
        text = material.get(BANDS_PROPERTY)
        if not text or not material.use_nodes:
            continue
        nodes = [node for node in material.node_tree.nodes if node.bl_idname in DISPERSIVE_NODES]
        if nodes:
            found.append((material, json.loads(text), nodes))
    return found


def band_count(found):
    counts = {len(bands) for _, bands, _ in found}
    if len(counts) != 1:
        raise failed("dispersive materials disagree on their spectral bands; give every one the same band list")
    return counts.pop()


class BandIndices:
    def __init__(self, found):
        self.found = found
        self.saved = [[node.inputs["IOR"].default_value for node in nodes] for _, _, nodes in found]

    def set(self, band):
        for _, bands, nodes in self.found:
            for node in nodes:
                node.inputs["IOR"].default_value = bands[band]["ior"]

    def restore(self):
        for (_, _, nodes), values in zip(self.found, self.saved):
            for node, value in zip(nodes, values):
                node.inputs["IOR"].default_value = value


def combined_channels(spec):
    names = list(spec.channelnames)
    picked = []
    for colour in ("R", "G", "B"):
        matches = [index for index, name in enumerate(names) if name.endswith("Combined." + colour)]
        if not matches:
            raise failed("the band render has no Combined pass to sum")
        picked.append(matches[0])
    return picked


def summed(paths, weights, target):
    import OpenImageIO as oiio

    total = None
    base = None
    for path, weight in zip(paths, weights):
        image = oiio.ImageInput.open(path)
        if image is None:
            raise failed(f"cannot read the band render {os.path.basename(path)}")
        try:
            spec = image.spec()
            pixels = image.read_image(0, 0, 0, spec.nchannels, "float")
        finally:
            image.close()
        channels = combined_channels(spec)
        if base is None:
            base, total = (spec, pixels.copy()), numpy.zeros((spec.height, spec.width, 3), dtype=numpy.float64)
        total += pixels[:, :, channels] * numpy.asarray(weight, dtype=numpy.float64)
    spec, pixels = base
    pixels[:, :, combined_channels(spec)] = total.astype(numpy.float32)
    out = oiio.ImageOutput.create(target)
    if out is None or not out.open(target, spec):
        raise failed("cannot write the summed spectral image")
    try:
        out.write_image(pixels)
    finally:
        out.close()
    return target


def spectral_layers(render, folder, found):
    count = band_count(found)
    weights = [band["rgb"] for band in found[0][1]]
    indices = BandIndices(found)
    paths = []
    try:
        for band in range(count):
            indices.set(band)
            paths.append(render(f"band_{band}.exr"))
    finally:
        indices.restore()
    target = os.path.join(folder, "spectral.exr")
    return summed(paths, weights, target), count
