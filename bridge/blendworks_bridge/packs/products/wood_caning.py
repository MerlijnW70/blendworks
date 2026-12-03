import numpy

from ...core.errors import bad_args
from .wood_build import new_part, wood_part
from .wood_cane import (BINDER_SHARE, CANE_THICKNESS, HOLE_SHARE, PITCH_SOURCE, PITCH_STRANDS, SEVEN_STEP_SOURCE, SKIN_SOURCE, Layout, binder_path, hole_cutters, holes_on, ribbon,
                        seven_step, strand_mesh)
from .wood_cane_shader import CANE_SOURCE
from .wood_grain import frame_of, new_frame
from .wood_joinery import cut, temporary, world_axis
from .wood_rush import FOUR_CORNER_SOURCE, PLY_SOURCE, cord_mesh, four_corner_paths
from .wood_rush_shader import RUSH_SOURCE, tone_attribute
from .wood_weave import sag_depth, seat_frame


def seat_loop(args):
    if args.get("ring"):
        ring = wood_part(args["ring"])
        frame = frame_of(ring)
        if not frame.get("closed"):
            raise bad_args(f"{args['ring']} is not a closed ring; bend it with closed true")
        path = numpy.array([tuple(point) for point in world_axis(ring)])[:-1]
        top = float(path[:, 2].max()) + frame["section"]["thickness"] / 2.0
        return [ring], path, top
    if not args.get("rails"):
        raise bad_args("give the four rails or a ring to weave on")
    rails = [wood_part(name) for name in args["rails"]]
    corners, tops = [], []
    for rail in rails:
        path = numpy.array([tuple(point) for point in world_axis(rail)])
        section = frame_of(rail)["section"]
        corners.append(path[0])
        tops.append(float(path[:, 2].max()) + section.get("thickness", section.get("diameter", 0.02)) / 2.0)
    return rails, numpy.array(corners), max(tops)


def strand_width(pitch):
    return PITCH_STRANDS[min(PITCH_STRANDS, key=lambda value: abs(value - pitch))]


def cane_part(ctx, name, data, path, years_look, strand=None):
    textile, width, thickness, shape = strand or ("cane", 0.003, CANE_THICKNESS, "rect")
    frame = new_frame([path[0], path[-1]], (0.0, 0.0, 1.0), "ash", "riven", width, thickness, 0)
    frame["section"] = {"kind": "shaved", "shape": shape, "width": width, "thickness": thickness, "facets": 12, "wander": 0.0, "edge": 0.0, "seed": 0}
    frame["textile"] = textile
    obj = new_part(ctx, name, data, frame)
    if getattr(data, "tones", None):
        tone_attribute(obj.data, data.tones)
    if years_look is not None:
        obj.data.materials.clear()
        obj.data.materials.append(years_look)
    return obj


def cane_seat(ctx, args, look):
    if args["material"] != "cane":
        raise bad_args("the seven-step pattern is woven in strand cane")
    hosts, loop, top = seat_loop(args)
    pitch = args["pitch"]
    width = strand_width(pitch)
    holes = holes_on(loop, pitch)
    cutter = f"{args['name']}__holes"
    for host in hosts:
        temporary(ctx, cutter, hole_cutters(holes, top, 0.05, width * HOLE_SHARE / 2.0))
        cut(ctx, host.name, cutter, keep=False)
    ctx.view_layer.update()
    centre = loop[:, :2].mean(axis=0)
    radius = float(numpy.max(numpy.linalg.norm(loop[:, :2] - centre, axis=1)))
    sag = sag_depth("cane", args["years"])
    layout = Layout(loop, holes, pitch, width, top, sag, radius)
    made = []
    for index, (name, paths) in enumerate(seven_step(layout).items()):
        if paths:
            made.append(cane_part(ctx, f"{args['name']}_{name}", strand_mesh(paths, width, CANE_THICKNESS, index), paths[0], look).name)
    binder = binder_path(layout)
    made.append(cane_part(ctx, f"{args['name']}_binder", ribbon(binder, width * BINDER_SHARE, CANE_THICKNESS, closed=True), binder, look).name)
    return {"strands": made, "holes": len(holes), "pitch": pitch, "strand_width": width, "sag": round(sag, 4), "material": "cane", "pattern": "seven_step",
            "source": [SEVEN_STEP_SOURCE, PITCH_SOURCE, SKIN_SOURCE, CANE_SOURCE]}


def rush_seat(ctx, args, spec, rails, look):
    if spec["shape"] != "round":
        raise bad_args("the four-corner pattern is worked in a round strand: rush or cord")
    frame = seat_frame(rails)
    sag = sag_depth(args["material"], args["years"])
    groups, middle, rounds = four_corner_paths(frame, spec, sag)
    made = []
    for name, paths in [(f"corner_{k}", group) for k, group in enumerate(groups)] + [("middle", middle)]:
        if paths:
            strand = (args["material"], spec["width"], spec["thickness"], spec["shape"])
            made.append(cane_part(ctx, f"{args['name']}_{name}", cord_mesh(paths, spec["width"] / 2.0, args["seed"] * 31 + len(made)), paths[0], look, strand).name)
    return {"strands": made, "rounds": rounds, "middle": len(middle), "sag": round(sag, 4), "material": args["material"], "pattern": "four_corner",
            "source": [FOUR_CORNER_SOURCE, PLY_SOURCE, spec["source"]] + ([RUSH_SOURCE] if args["material"] == "rush" else [])}
