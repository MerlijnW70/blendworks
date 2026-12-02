"""Builds a studio place: a paper cyclorama, the subject turned to the light on its stand, product lighting of studio practice and the hero camera."""

import math

from . import studio_rules
from .place_rules import STUDIO_RULES
from .place_stages import Stage, run

PRACTICE = studio_rules.PRACTICE


class Studio:
    def __init__(self, calls, plan):
        self.call = calls
        self.plan = plan
        self.backdrop = dict(STUDIO_RULES[plan["place"]]["backdrop"])
        self.shots = []
        self.subject = None
        self.stand = None


def world(site):
    site.call.working_on("world")
    site.call("new_scene")


def cyclorama(site):
    site.call.working_on("cyclorama")
    rule = site.backdrop
    width, depth, height, radius, back = rule["width"], rule["depth"], rule["height"], rule["radius"], rule["wall"]
    steps = studio_rules.CURVE_STEPS
    profile = [[-depth / 2.0, 0.0], [back - radius, 0.0]]
    profile += [[back - radius + radius * math.sin(math.pi * 0.5 * k / steps), radius - radius * math.cos(math.pi * 0.5 * k / steps)] for k in range(1, steps + 1)]
    profile += [[back, height]]
    vertices = [[x, y, z] for x in (-width / 2.0, width / 2.0) for y, z in profile]
    count = len(profile)
    faces = [[k, k + 1, count + k + 1, count + k] for k in range(count - 1)]
    site.call("mesh_from_data", name="cyclorama", vertices=vertices, faces=faces)
    site.call("shade_smooth", name="cyclorama")
    site.call("material_procedural", name="studio_paper", paper=dict(studio_rules.PAPER))
    site.call("assign_material", name="cyclorama", material="studio_paper")


def subject_item(site):
    props = [item for item in site.plan["elements"] if item["stage"] == "props"]
    stands = [item for item in props if item["command"] == "display_stand"]
    others = [item for item in props if item["command"] != "display_stand"]
    return (others[0] if others else None), (stands[0] if stands else None)


def subject(site):
    item, stand = subject_item(site)
    if item is None:
        return None
    site.call.working_on(item["what"])
    name = item["element"].replace(" ", "_")
    args = {key: value for key, value in item["args"].items() if key != "item"}
    made = site.call(item["command"], name=name, location=[0.0, 0.0, 0.0], **args, **item["with"])
    turn = item["turn"] if item["turn"] is not None else -studio_rules.SUBJECT_TURN
    site.call("transform", name=name, rotation=[0.0, 0.0, turn])
    site.subject = (name, item["command"])
    if stand is not None:
        site.call.working_on(stand["what"])
        site.call("display_stand", name="stand", target=name, floor=0.0, **stand["with"])
        site.stand = "stand"
    return {"subject": name, "design": made.get("design")}


def union_bounds(site, pattern):
    found = site.call("scene_info", names=pattern, detail="objects", limit=1000)["objects"]
    lows = [entry["bounds"]["min"] for entry in found if entry.get("bounds")]
    highs = [entry["bounds"]["max"] for entry in found if entry.get("bounds")]
    return [min(point[k] for point in lows) for k in range(3)], [max(point[k] for point in highs) for k in range(3)]


def around(centre, azimuth, elevation, distance, facing):
    angle = math.radians(azimuth + facing)
    up = math.radians(elevation)
    return [centre[0] + distance * math.cos(up) * math.sin(angle), centre[1] - distance * math.cos(up) * math.cos(angle), centre[2] + distance * math.sin(up)]


def strip(site, name, location, target, width, height, energy, color):
    count = max(1, round(height / width))
    direction = [target[k] - location[k] for k in range(3)]
    for index in range(count):
        offset = (index - (count - 1) / 2.0) * width
        part = f"{name}_{index + 1}"
        site.call("add_light", type="area", name=part, location=[location[0], location[1], location[2] + offset], energy=energy / count, size=width, color=color)
        site.call("look_at", name=part, point=[location[0] + direction[0], location[1] + direction[1], location[2] + offset + direction[2]])


def area(site, name, rule, centre, size, facing):
    site.call("add_light", type="area", name=name, location=around(centre, rule["azimuth"], rule["elevation"], rule["distance"] * size, facing),
              energy=rule["energy"] * size * size, size=rule["size"] * size, color=rule["color"])
    site.call("look_at", name=name, point=centre)


def product_light(site, centre, size, backdrop, facing=0.0):
    scale = size * size
    site.call("set_world", **PRACTICE["world"])
    area(site, "key", PRACTICE["key"], centre, size, facing)
    strips = PRACTICE["strips"]
    for side, name in ((-1.0, "strip_left"), (1.0, "strip_right")):
        location = around(centre, side * strips["azimuth"], strips["elevation"], strips["distance"] * size, facing)
        strip(site, name, location, centre, strips["width"] * size, strips["height"] * size, strips["energy"] * scale, strips["color"])
    area(site, "rim", PRACTICE["rim"], centre, size, facing)
    light = PRACTICE["background"]
    spot = [backdrop[0], backdrop[1] - light["distance"] * size, backdrop[2] + light["lift"] * size]
    site.call("add_light", type="area", name="backdrop_light", location=spot, energy=light["energy"] * scale, size=light["size"] * size, color=light["color"])
    site.call("look_at", name="backdrop_light", point=backdrop)


def hero_camera(site, bounds, eye_height, focus):
    low, high = bounds
    rule = PRACTICE["camera"]
    width = max(high[0] - low[0], high[1] - low[1])
    height = high[2] - low[2]
    frame_width = max(width, height * PRACTICE["aspect"]) / PRACTICE["fill_share"]
    distance = frame_width * PRACTICE["lens"] / PRACTICE["sensor"]
    centre = [(low[k] + high[k]) / 2.0 for k in range(3)]
    site.call("add_camera", name="eye", location=[centre[0], centre[1] - distance, eye_height], target=[centre[0], centre[1], eye_height], lens=PRACTICE["lens"])
    shift = rule["facing"] * (1.0 - PRACTICE["fill_share"]) / 2.0 * PRACTICE["third_reach"]
    lift = (centre[2] - eye_height) / frame_width
    focus_args = {"focus_object": focus} if focus else {}
    site.call("camera_setup", name="eye", fstop=rule["fstop"], exposure=rule["exposure"], view_transform=rule["view_transform"], look=rule["look"],
              shift_x=shift, shift_y=lift, **focus_args)


def light_and_camera(site):
    if site.subject is None:
        return None
    site.call.working_on("camera")
    name, command = site.subject
    subject_low, subject_high = union_bounds(site, f"{name}_*")
    low, high = list(subject_low), list(subject_high)
    if site.stand is not None:
        stand_low, stand_high = union_bounds(site, f"{site.stand}_*")
        low = [min(subject_low[k], stand_low[k]) for k in range(3)]
        high = [max(subject_high[k], stand_high[k]) for k in range(3)]
    centre = [(subject_low[k] + subject_high[k]) / 2.0 for k in range(3)]
    size = max(high[k] - low[k] for k in range(3))
    part = studio_rules.EYE_PART.get(command)
    if part is not None:
        axis = site.call("scene_info", names=f"{name}_{part}", detail="objects")["objects"][0]["bounds"]
        eye = (axis["min"][2] + axis["max"][2]) / 2.0
    else:
        eye = centre[2]
    site.call.working_on("light")
    product_light(site, centre, size, [centre[0], site.backdrop["wall"], centre[2]])
    site.call.working_on("camera")
    focus = studio_rules.FOCUS_PART.get(command)
    hero_camera(site, (low, high), eye, f"{name}_{focus}" if focus else None)
    site.shots.append({"view": "hero", "camera": "eye"})
    return {"eye_height": round(eye, 4), "size": round(size, 4)}


STAGES = (
    Stage("world", (), world, "an empty scene in metres"),
    Stage("cyclorama", ("world",), cyclorama, "the seamless paper the subject stands on"),
    Stage("subject", ("cyclorama",), subject, "the subject turned three-quarters to the key, on its stand"),
    Stage("light", ("subject",), light_and_camera, "lights and camera are measured from the subject and its stand"),
)


def stages(plan):
    return STAGES


def build(calls, plan):
    site = Studio(calls, plan)
    return site, run(STAGES, site)
