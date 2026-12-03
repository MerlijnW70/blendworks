import math

import numpy

from ..limits_wood import LAST_PIECE, LEAST_PIECES, MOST_PIECES, SPIRAL_LIMIT
from ....core.errors import bad_args
from ....core.limits import MAX_SEED
from ....core.registry import command
from ....core.schema import EXISTS, integer, number, ref, string
from ..wood_build import part_report, set_mesh, wood_part
from ..wood_grain import frame_of, store_frame, transported_frames
from ..wood_stem import turned
from ..wood_log import SPIRAL_SLOPE, SPIRAL_SOURCE, SPLIT_SOURCE, piece_layout
from ..wood_sections import shaped


def turned_log(log, delta):
    rotated = dict(log, harmonics=[[k, amount, phase + k * delta, drift] for k, amount, phase, drift in log["harmonics"]])
    if log.get("stem"):
        rotated["stem"] = turned(log["stem"], delta)
    return rotated


@command(
    "wood_rive",
    "Rive a round log or branch with froe and wedges into halves, quarters or more and keep one piece on the part's axis; its faces wander and twist with the fibres.",
    {
        "name": ref(string("Round log or branch to split (wood_stock cut round)."), "object", EXISTS),
        "pieces": integer("How many pieces the round is split into.", LEAST_PIECES, MOST_PIECES, 4),
        "piece": integer("Which piece to keep, counted round the log from 0.", 0, LAST_PIECE, 0),
        "twist": number("Spiral grain as a slope (fibres turn this far sideways per unit of length); the split follows it.", 0.0, SPIRAL_LIMIT, SPIRAL_SLOPE),
        "seed": integer("Seed of where the froe goes in and how the split wanders.", 0, MAX_SEED, 0),
    },
    ["name"],
    family="shapes",
    intents=("rive a branch into quarters for stool legs", "split a log with a froe", "cleave a green billet along the grain"),
    nearest=(("fracture", "for a broken rock or a shattered object"),),
)
def wood_rive(ctx, args):
    obj = wood_part(args["name"])
    frame = frame_of(obj)
    if frame.get("cut") != "round" or frame["section"]["kind"] != "slab":
        raise bad_args(f"{args['name']} is not a whole round; cut it with wood_stock cut round first")
    if args["piece"] >= args["pieces"]:
        raise bad_args(f"piece is counted from 0 and the round is split into {args['pieces']}")
    log = frame["log"]
    layout = piece_layout(log, args["pieces"], args["piece"], args["seed"])
    a, b = (numpy.asarray(point, dtype=float) for point in (frame["path"][0], frame["path"][-1]))
    _, side, normal = transported_frames([a, b], frame["up"])[0]
    cx, cy = layout["centroid"]
    path = [a, b]
    up = side * math.cos(layout["middle"]) + normal * math.sin(layout["middle"])
    _, new_side, new_normal = transported_frames(path, up)[0]
    pith = -(side * cx + normal * cy)
    delta = math.atan2(float(new_side @ normal), float(new_side @ side))
    reach = (log["radius"] * 1.18) / 2.0
    bound = {"kind": "sector", "angles": [angle - delta for angle in layout["angles"]], "twist": args["twist"] / reach, "seed": args["seed"]}
    frame.update({"path": [list(map(float, point)) for point in path], "up": [float(v) for v in up], "pith": [float(pith @ new_side), float(pith @ new_normal)],
                  "log": turned_log(log, delta), "bound": bound, "cut": "riven", "width": layout["width"], "thickness": layout["thickness"]})
    frame["section"] = dict(bound, kind="riven", width=layout["width"], thickness=layout["thickness"])
    store_frame(obj, frame)
    set_mesh(obj, shaped(frame))
    report = part_report(obj)
    report["piece"] = {"of": args["pieces"], "index": args["piece"], "width": round(layout["width"], 4), "thickness": round(layout["thickness"], 4),
                       "twist_degrees_per_metre": round(math.degrees(bound["twist"]), 1), "sources": [SPIRAL_SOURCE, SPLIT_SOURCE]}
    return report
