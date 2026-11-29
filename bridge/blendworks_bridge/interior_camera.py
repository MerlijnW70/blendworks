"""Interior framing the way architectural photographers shoot: the camera held level so verticals stay vertical
(two-point perspective), and the frame moved up or down with the lens shift instead of tilting the camera."""

import math

from mathutils import Euler, Vector

LARGEST_SHIFT = 2.0


def level(camera):
    """Level a camera on its heading and shift the lens so the point it aimed at stays where it was in the frame;
    returns the pitch it had and the shift it got."""
    forward = camera.matrix_world.to_3x3() @ Vector((0.0, 0.0, -1.0))
    forward.normalize()
    pitch = math.asin(max(-1.0, min(1.0, forward.z)))
    heading = math.atan2(forward.y, forward.x) - math.pi / 2.0
    camera.rotation_mode = "XYZ"
    camera.rotation_euler = Euler((math.pi / 2.0, 0.0, heading), "XYZ")
    data = camera.data
    width = data.sensor_width if data.sensor_fit != "VERTICAL" else data.sensor_height
    shift = math.tan(pitch) * data.lens / width
    data.shift_y = max(-LARGEST_SHIFT, min(LARGEST_SHIFT, shift))
    return {"camera": camera.name, "pitch_removed": round(math.degrees(pitch), 4), "shift_y": round(data.shift_y, 6)}
