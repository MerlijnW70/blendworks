import json
import os
import sys

import bpy
import numpy

LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])
CELL = 2


def diffuse_path(folder):
    with open(os.path.join(folder, "LICENSE.json"), encoding="utf-8") as handle:
        return os.path.join(folder, json.load(handle)["maps"]["Diffuse"])


def measured(path):
    image = bpy.data.images.load(path, check_existing=False)
    width, height = image.size
    pixels = numpy.empty(width * height * image.channels, dtype=numpy.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    encoded = pixels.reshape(height, width, -1)[:, :, :3].astype(float)
    linear = numpy.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4)
    luminance = linear @ LUMINANCE
    rows, columns = height // CELL, width // CELL
    cells = luminance[: rows * CELL, : columns * CELL].reshape(rows, CELL, columns, CELL).mean(axis=(1, 3))
    across_x = float(numpy.abs(numpy.diff(luminance, axis=1)).mean())
    across_y = float(numpy.abs(numpy.diff(luminance, axis=0)).mean())
    return {"contrast": round(float(cells.std() / cells.mean()), 3), "grain": "x" if across_x < across_y else "y", "mean": round(float(luminance.mean()), 4)}


def main(textures):
    for name in sorted(os.listdir(textures)):
        folder = os.path.join(textures, name)
        if os.path.isfile(os.path.join(folder, "LICENSE.json")):
            print("look", name, json.dumps(measured(diffuse_path(folder))))


main(sys.argv[sys.argv.index("--") + 1])
