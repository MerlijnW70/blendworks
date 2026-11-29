"""A lived-in dining room in daylight: a room shell with a window and a door to the hall, an oak plank floor, painted
walls, skirting and cornice, a table with chairs, and the sun falling through the window across the floor.

Run: blender -b --factory-startup --python docs/examples/interior_room.py -- <out dir> [--profile smoke|final]
BLENDWORKS_INTERIOR_AGE sets the age from 0 (new) to 1 (old and neglected); the default 0.35 is lived in."""

import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge import Handler

import scene_profile

PROFILE = scene_profile.load("interior-room")
OUT = PROFILE.out
AGE = float(os.environ.get("BLENDWORKS_INTERIOR_AGE", "0.35"))
HANDLER = None
LOG = []
WALLS = "House_walls"
TABLE = (2.55, 2.25, 4.0)


def cmd(name, /, **args):
    started = time.perf_counter()
    reply = HANDLER.handle({"cmd": name, "args": args})
    if not reply["ok"]:
        raise RuntimeError(f"{name}: {reply['error']['message']}")
    LOG.append({"cmd": name, "seconds": round(time.perf_counter() - started, 3)})
    print(f"ok {name} {LOG[-1]['seconds']} s", flush=True)
    return reply["result"]


def shell():
    cmd("room", age=AGE, rooms=[{"name": "Dining", "plan": [[0.0, 0.0], [5.2, 0.0], [5.2, 4.4], [0.0, 4.4]]},
                                {"name": "Hall", "plan": [[5.2, 0.0], [7.6, 0.0], [7.6, 4.4], [5.2, 4.4]]}],
        openings=[{"name": "window", "kind": "window", "at": [2.4, 0.0], "width": 1.6, "height": 1.45, "sill": 0.8},
                  {"name": "hall_door", "kind": "door", "at": [5.2, 3.3], "room": "Dining"},
                  {"name": "hall_window", "kind": "window", "at": [6.4, 0.0], "width": 0.9}])
    cmd("window", walls=WALLS, opening="window", bars=[1, 1], open=9.0, open_sash=1)
    cmd("window", walls=WALLS, opening="hall_window", seed=3)
    cmd("door", walls=WALLS, opening="hall_door", open=48.0, hinge="right", swing="in", panels=2)


def furniture():
    """The dining table and four chairs from the prop families, set the way a room is used: the table a little turned,
    the chairs at uneven angles, one pulled out."""
    x, y, heading = TABLE
    cmd("prop_family", family="furniture/table", name="table", seed=2, location=[x, y, 0.0], dimensions={"length": 1.6, "width": 0.9},
        styles={"top": "planks", "leg": "square_tapered"})
    cmd("transform", name="table", rotation=[0.0, 0.0, heading])
    turn = math.radians(heading)
    for index, (dx, dy, twist) in enumerate([(-0.42, -0.72, 6.0), (0.45, -0.98, -17.0), (-0.4, 0.66, 4.0), (0.42, 0.7, -3.0)]):
        cx, cy = x + dx * math.cos(turn) - dy * math.sin(turn), y + dx * math.sin(turn) + dy * math.cos(turn)
        facing = math.degrees(math.atan2(x - cx, -(y - cy))) + twist
        cmd("prop_family", family="furniture/chair", name=f"chair_{index}", seed=5, location=[cx, cy, 0.0])
        cmd("transform", name=f"chair_{index}", rotation=[0.0, 0.0, facing])


def finishes():
    chairs = [f"chair_{index}" for index in range(4)]
    cmd("floor_finish", walls=WALLS, room="Dining", pattern="planks", material="oak", angle=90.0, furniture=["table"], seed=2)
    cmd("floor_finish", walls=WALLS, room="Hall", pattern="tiles", material="terracotta", size=0.25, offset=0.0, seed=5)
    cmd("wall_finish", walls=WALLS, room="Dining", kind="paint", color=[0.72, 0.68, 0.6], furniture=chairs, seed=4)
    cmd("wall_finish", walls=WALLS, room="Hall", kind="wallpaper", color=[0.6, 0.6, 0.52], ink=[0.32, 0.4, 0.33], pattern="stripes", repeat=0.18, seed=6)
    cmd("trim", walls=WALLS, room="Dining", furniture=chairs, seed=1)
    cmd("trim", walls=WALLS, room="Hall", cornice=0.0, seed=2)


def outside():
    """What the windows look out on, from the engine's own tools: fair-weather cumulus, a hedge, garden birches, a lawn,
    the brick house across the street and the land beyond."""
    cmd("add_camera", name="eye", location=[0.45, 3.95, 1.45], target=[3.7, 1.0, 0.95], lens=18.0)
    cmd("surroundings", walls=WALLS, sun={"elevation": 31.0, "azimuth": 200.0}, detail=PROFILE.choose("low", "full"),
        budget=PROFILE.budget(400_000), seed=3)


def light():
    cmd("daylight", walls=WALLS, exposure_room="Dining", camera="eye")
    cmd("camera_setup", name="eye", fstop=5.6, focus_distance=3.0)


def main():
    global HANDLER
    os.makedirs(OUT, exist_ok=True)
    HANDLER = Handler(OUT, allow_python=False, desktop=False)
    cmd("new_scene")
    shell()
    furniture()
    outside()
    finishes()
    light()
    cmd("save_blend", path="interior-room.blend")
    final = cmd("render_final", **PROFILE.shot("interior.png", "eye"))
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"profile": PROFILE.name, "age": AGE, "render": {key: final[key] for key in ("samples", "device", "exposure") if key in final},
                   "commands": LOG}, handle, indent=1)


if __name__ == "__main__":
    main()
