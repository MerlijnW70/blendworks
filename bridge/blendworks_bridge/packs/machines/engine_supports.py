import re

import bpy

GROUNDED = ("block", "head", "main_cap", "cam_cap", "timing_cover", "alternator")
VALVETRAIN = ("valve", "bucket", "retainer", "spring")


def keys_like(engine, pattern):
    return [key for key in engine.parts if re.fullmatch(pattern, key)]


def supports_of(engine, key):
    role = engine.roles[key]
    bank = engine.banks.get(key)
    if role == "crankshaft":
        return ["block"] + keys_like(engine, r"main_cap_\d+")
    if role in ("piston", "rings", "wrist_pin"):
        return [f"rod_{key.rsplit('_', 1)[1]}"]
    if role == "rod":
        return ["crankshaft"]
    if role in VALVETRAIN:
        return [f"head_{bank + 1}"]
    if role == "camshaft":
        _, number, side = key.split("_", 2)
        return [f"head_{number}"] + keys_like(engine, rf"cam_cap_{number}_{side}_\d+")
    if role == "sprocket":
        parts = key.split("_")
        if parts[0] == "tensioner":
            return ["block", f"head_{parts[1]}", "timing_cover"]
        return ["crankshaft"] if parts[2] == "crank" else [f"camshaft_{parts[1]}_{parts[2]}"]
    if role == "chain":
        number = key.split("_")[1]
        return keys_like(engine, rf"sprocket_{number}_\w+") + [f"tensioner_{number}"]
    if role == "flywheel":
        return ["crankshaft"]
    if role == "pulley":
        if key == "crank_pulley":
            return ["crankshaft"]
        return ["alternator"] if key == "alternator_pulley" else ["timing_cover", "block"]
    return list(engine.hosts.get(key, ()))


def supported(engine):
    moving = {obj.name for obj, _ in engine.movers}
    held = {key for key, obj in engine.parts.items() if obj.name not in moving and engine.roles[key] in GROUNDED}
    pending = [key for key, obj in engine.parts.items() if obj.name in moving]
    changed = True
    while changed:
        changed = False
        for key in list(pending):
            if any(support in held for support in supports_of(engine, key)):
                held.add(key)
                pending.remove(key)
                changed = True
    return held, pending


def prune_unsupported(engine):
    removed = []
    while True:
        held, loose = supported(engine)
        if not loose:
            return removed
        for key in loose:
            obj = engine.parts[key]
            removed.append(obj.name)
            bpy.data.objects.remove(obj)
        engine.drop(removed)
