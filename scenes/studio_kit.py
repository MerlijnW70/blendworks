import os

CLIP_LEVEL = 0.98
LARGEST_CLIPPED_SHARE = 0.005


def clipped_share(path):
    import bpy
    import numpy
    image = bpy.data.images.load(path, check_existing=False)
    try:
        pixels = numpy.empty(image.size[0] * image.size[1] * image.channels, dtype=numpy.float32)
        image.pixels.foreach_get(pixels)
        rgb = pixels.reshape(-1, image.channels)[:, :3]
        luminance = rgb @ numpy.array([0.2126, 0.7152, 0.0722], dtype=numpy.float32)
        return float(numpy.mean(luminance > CLIP_LEVEL))
    finally:
        bpy.data.images.remove(image)


def refuse_clipping(path):
    clipped = clipped_share(path)
    if clipped > LARGEST_CLIPPED_SHARE:
        raise RuntimeError(f"{os.path.basename(path)}: {clipped:.4f} of the frame is clipped above {CLIP_LEVEL}")
    return clipped
