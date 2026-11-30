import math

THIRD_REACH = 0.85

PRACTICE = {
    "source": "F. Hunter, S. Biver, P. Fuqua, Light: Science and Magic, 5th ed., Focal Press 2015, ch. 5-7 (metal, glossy edges, backgrounds)",
    "key": {"azimuth": -55.0, "elevation": 52.0, "distance": 2.4, "size": 4.0, "basis": "large soft key high at the front side, wide as a scrim so flat metal shows a falloff"},
    "strips": {"azimuth": 95.0, "elevation": 8.0, "distance": 1.4, "width": 0.2, "height": 1.1, "basis": "tall strips beside and behind draw edge highlights"},
    "rim": {"azimuth": 165.0, "elevation": 38.0, "distance": 2.0, "size": 0.6, "basis": "back light separates the subject from the background"},
    "background": {"distance": 1.4, "size": 1.0, "basis": "a light on the backdrop behind the subject; its falloff darkens the edges"},
    "fill_share": 0.62,
    "clip": {"level": 0.98, "largest_share": 0.005, "basis": "highlights on large flat metal stay below clipping; only specular glints may clip"},
    "lens": 85.0,
    "sensor": 36.0,
}


def around(centre, azimuth, elevation, distance, facing):
    angle = math.radians(azimuth + facing)
    up = math.radians(elevation)
    return [centre[0] + distance * math.cos(up) * math.sin(angle), centre[1] - distance * math.cos(up) * math.cos(angle), centre[2] + distance * math.sin(up)]


def strip(cmd, name, location, target, width, height, energy):
    count = max(1, round(height / width))
    direction = [target[k] - location[k] for k in range(3)]
    for index in range(count):
        offset = (index - (count - 1) / 2.0) * width
        part = f"{name}_{index + 1}"
        cmd("add_light", type="area", name=part, location=[location[0], location[1], location[2] + offset], energy=energy / count, size=width,
            color=[1.0, 0.98, 0.95])
        cmd("look_at", name=part, point=[location[0] + direction[0], location[1] + direction[1], location[2] + offset + direction[2]])


def product_light(cmd, centre, size, backdrop, facing=0.0):
    scale = size * size
    key = PRACTICE["key"]
    cmd("set_world", color=[0.005, 0.005, 0.006], strength=1.0)
    cmd("add_light", type="area", name="key", location=around(centre, key["azimuth"], key["elevation"], key["distance"] * size, facing),
        energy=90.0 * scale, size=key["size"] * size, color=[1.0, 0.97, 0.93])
    cmd("look_at", name="key", point=centre)
    strips = PRACTICE["strips"]
    for side, name in ((-1.0, "strip_left"), (1.0, "strip_right")):
        location = around(centre, side * strips["azimuth"], strips["elevation"], strips["distance"] * size, facing)
        strip(cmd, name, location, centre, strips["width"] * size, strips["height"] * size, 22.0 * scale)
    rim = PRACTICE["rim"]
    cmd("add_light", type="area", name="rim", location=around(centre, rim["azimuth"], rim["elevation"], rim["distance"] * size, facing),
        energy=160.0 * scale, size=rim["size"] * size, color=[0.92, 0.95, 1.0])
    cmd("look_at", name="rim", point=centre)
    light = PRACTICE["background"]
    spot = [backdrop[0], backdrop[1] - light["distance"] * size, backdrop[2] + 0.3 * size]
    cmd("add_light", type="area", name="backdrop_light", location=spot, energy=12.0 * scale, size=light["size"] * size, color=[0.95, 0.96, 1.0])
    cmd("look_at", name="backdrop_light", point=backdrop)


def hero_camera(cmd, name, bounds, eye_height, facing_side, focus):
    low, high = bounds
    width = max(high[0] - low[0], high[1] - low[1])
    height = high[2] - low[2]
    frame_width = max(width, height * 16.0 / 9.0) / PRACTICE["fill_share"]
    distance = frame_width * PRACTICE["lens"] / PRACTICE["sensor"]
    centre = [(low[k] + high[k]) / 2.0 for k in range(3)]
    location = [centre[0], centre[1] - distance, eye_height]
    cmd("add_camera", name=name, location=location, target=[centre[0], centre[1], eye_height], lens=PRACTICE["lens"])
    shift = facing_side * (1.0 - PRACTICE["fill_share"]) / 2.0 * THIRD_REACH
    lift = (centre[2] - eye_height) / frame_width
    cmd("camera_setup", name=name, fstop=5.6, focus_object=focus, exposure=0.0, view_transform="AgX", look="base_contrast", shift_x=shift, shift_y=lift)
    return distance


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
