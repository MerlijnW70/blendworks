import bpy
from bpy_extras import anim_utils

CHANNELS = (("location", 3), ("rotation_euler", 3), ("scale", 3))


def samples(mover, frames, frames_per_turn, start):
    values = {path: [[] for _ in range(size)] for path, size in CHANNELS}
    previous = None
    for frame in frames:
        matrix = mover(start + 360.0 * frame / frames_per_turn)
        location, rotation, scale = matrix.decompose()
        euler = rotation.to_euler("XYZ") if previous is None else rotation.to_euler("XYZ", previous)
        previous = euler
        for index in range(3):
            values["location"][index].append(location[index])
            values["rotation_euler"][index].append(euler[index])
            values["scale"][index].append(scale[index])
    return values


def write_curve(bag, path, index, frames, values):
    fcurve = bag.fcurves.find(path, index=index) or bag.fcurves.new(path, index=index)
    fcurve.keyframe_points.clear()
    fcurve.keyframe_points.add(len(frames))
    flat = []
    for frame, value in zip(frames, values):
        flat.extend((float(frame), float(value)))
    fcurve.keyframe_points.foreach_set("co", flat)
    for point in fcurve.keyframe_points:
        point.interpolation = "LINEAR"
    fcurve.update()


def track(obj, action, slot, end):
    data = obj.animation_data or obj.animation_data_create()
    data.action = None
    for old in list(data.nla_tracks):
        if old.name == action.name:
            data.nla_tracks.remove(old)
    layer = data.nla_tracks.new()
    layer.name = action.name
    strip = layer.strips.new(action.name, 0, action)
    if strip.action_slot != slot:
        strip.action_slot = slot
    strip.action_frame_start = 0
    strip.action_frame_end = end


def make_clip(ctx, engine, name, revolutions, frames_per_turn, start=0.0):
    end = revolutions * frames_per_turn
    frames = list(range(end + 1))
    action = bpy.data.actions.new(name)
    action.use_frame_range = True
    action.frame_start, action.frame_end = 0, end
    for obj, mover in engine.movers:
        slot = action.slots.new(id_type="OBJECT", name=obj.name)
        bag = anim_utils.action_ensure_channelbag_for_slot(action, slot)
        values = samples(mover, frames, frames_per_turn, start)
        for path, size in CHANNELS:
            for index in range(size):
                write_curve(bag, path, index, frames, values[path][index])
        track(obj, action, slot, end)
    ctx.scene.frame_start, ctx.scene.frame_end = 0, end
    return {"clip": action.name, "frames": end + 1, "animated": len(engine.movers)}
