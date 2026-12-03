import numpy

from ..limits_wood import MOST_PLIES, ROUGH, LEAST_FACETS, LEAST_FORM_POINTS, LEAST_PART_SIZE, LEAST_STATIONS, MOST_FACETS, STATIONS, WANDER
from ....core.errors import bad_args
from ....core.limits import MAX_LENGTH, FRACTION, MAX_CURVE_POINTS, MAX_SEED
from ....core.registry import command
from ....core.schema import EXISTS, array, boolean, integer, number, point2, point3, points3, ref, string, vector3
from ...materials.timber import LATHE_ATTRIBUTE
from ..wood_bending import SPRINGBACK, bend, inward
from ..wood_build import part_report, set_mesh, wood_part
from ..wood_grain import frame_of, store_frame
from ..wood_rebuild import rebuilt_by_recipe
from ..wood_sections import shaped
from .wood_recipe import replay

SIZE_SAMPLES = 101
STATION = point3("[t from 0 at the start to 1 at the end, width share, thickness share]")


def checked_stations(stations):
    if not stations:
        return [(0.0, 1.0, 1.0), (1.0, 1.0, 1.0)]
    out = sorted((float(t), float(w), float(h)) for t, w, h in stations)
    if out[0][0] > 0.0 or out[-1][0] < 1.0:
        raise bad_args("stations must run from t 0 to t 1")
    if min(min(w, h) for _, w, h in out) <= 0.0 or max(max(w, h) for _, w, h in out) > 1.0:
        raise bad_args("station sizes are fractions of the width and thickness, above 0 and at most 1")
    return out


@command(
    "wood_shave",
    "Shave a wood part with drawknife and spokeshave to a round or rectangular section that changes along it, faceted and slightly irregular by hand.",
    {
        "name": ref(string("Wood part to shave (from wood_stock, before bending)."), "object", EXISTS),
        "shape": string("round (spindles, bows, rungs), rect (slats, arm rails) or sculpted (spokeshaved and sanded smooth, from round to square by squareness).", ["round", "rect", "sculpted"], "round"),
        "squareness": array(point2("[t from 0 at the start to 1 at the end, 0 round to 1 nearly square]"), "sculpted: how square the section is along the part, blended smoothly.", LEAST_STATIONS, STATIONS),
        "width": number("Largest size across, in metres; at most the blank's width.", LEAST_PART_SIZE, MAX_LENGTH),
        "thickness": number("Largest size along up, in metres; at most the blank's thickness.", LEAST_PART_SIZE, MAX_LENGTH),
        "stations": array(STATION, "[t from 0 at the start to 1 at the end, width share, thickness share]; default the same size all along.", LEAST_STATIONS, STATIONS),
        "facets": integer("Drawknife facets around a round section.", LEAST_FACETS, MOST_FACETS, 9),
        "wander": number("How far the shaved centre line strays from straight, as a hand-made part does, in units of 1.5 mm.", 0.0, WANDER, 1.0),
        "edge": number("Edge rounding of a rect section, in metres.", 0.0, MAX_LENGTH, 0.0015),
        "seed": integer("Seed of the hand errors.", 0, MAX_SEED, 0),
        "rough": number("How rough the shaving is left: 0 finished smooth, 1 straight from the drawknife or hatchet with broad uneven facets (rustic work).", 0.0, ROUGH, 0.0),
    },
    ["name"],
    family="shapes",
    intents=("shave a chair spindle with a drawknife", "spokeshave a bow blank to size", "shave a back slat thinner at its ends"),
    nearest=(("sweep", "for a pipe that is not wood"),),
)
def wood_shave(ctx, args):
    obj = wood_part(args["name"])
    frame = frame_of(obj)
    width = args.get("width") or frame["section"]["width"]
    thickness = args.get("thickness") or frame["section"]["thickness"]
    if width > frame["width"] + 1e-6 or thickness > frame["thickness"] + 1e-6:
        raise bad_args(f"the blank is {frame['width']:.4f} x {frame['thickness']:.4f} m; shaving only removes wood")
    frame["section"] = {"kind": "shaved", "shape": args["shape"], "width": width, "thickness": thickness, "stations": checked_stations(args.get("stations")),
                        "facets": args["facets"], "wander": args["wander"], "edge": args["edge"], "seed": args["seed"], "rough": args["rough"],
                        "squareness": sorted([float(t), min(max(float(v), 0.0), 1.0)] for t, v in args.get("squareness") or [])}
    store_frame(obj, frame)
    obj[LATHE_ATTRIBUTE] = 0.0
    set_mesh(obj, shaped(frame))
    report = part_report(obj)
    report["section"] = {"shape": args["shape"], "width": width, "thickness": thickness}
    return report


def in_part(obj, args):
    inverse = numpy.array(obj.matrix_world.inverted())
    form = [inverse[:3, :3] @ numpy.asarray(point, dtype=float) + inverse[:3, 3] for point in args["form"]]
    if args.get("up") is None:
        return form, args
    return form, dict(args, up=[float(value) for value in inverse[:3, :3] @ numpy.asarray(args["up"], dtype=float)])


@command(
    "wood_bend",
    "Steam-bend or laminate any wood part over a form curve; the grain follows the bend, it springs back a little and the least radius for its species or plies is checked.",
    {
        "name": ref(string("Wood part to bend: a blank, or a turned, shaved, sawn or carved part; it is bent along its grain axis."), "object", EXISTS),
        "form": points3("The form's curve the part is bent around, in metres, from the part's start to its end.", LEAST_FORM_POINTS, MAX_CURVE_POINTS),
        "springback": number("Share of the bend that springs back when the part leaves the form; the ends are pulled back into place.", 0.0, FRACTION, SPRINGBACK),
        "up": vector3("Thickness direction at the start of the bend; default towards the inside of the bend, or the ring's axis when closed."),
        "plies": integer("Glue the part up from this many thin plies over the form instead of steaming it solid: tighter bends, less springback, glue lines on the edges.", 1, MOST_PLIES, 1),
        "closed": boolean("Bend the part right round into a closed ring (seat and leg rings); its ends meet in a glued scarf and nothing springs back.", False),
    },
    ["name", "form"],
    family="shapes",
    intents=("steam-bend an ash bow for a Windsor chair", "bend a back slat over a form", "bend the back posts of a ladder-back chair"),
    nearest=(("sweep", "for a curved pipe that is not wood"),),
)
def wood_bend(ctx, args):
    rebuilt = rebuilt_by_recipe(ctx, args["name"], "path", args["form"], replay)
    if rebuilt is not None:
        return rebuilt
    obj = wood_part(args["name"])
    frame = frame_of(obj)
    form, args = in_part(obj, args)
    if args["closed"]:
        return closed_bend(obj, frame, form, args)
    straight = float(numpy.linalg.norm(numpy.asarray(frame["path"][-1]) - numpy.asarray(frame["path"][0])))
    form_length = sum(float(numpy.linalg.norm(b - a)) for a, b in zip(form, form[1:]))
    if len(frame["path"]) == 2 and form_length > straight * 1.02:
        raise bad_args(f"the blank is {straight:.3f} m long and the form needs {form_length:.3f} m; cut a longer blank")
    try:
        path, report = bend(form, bent_size(frame["section"], "thickness"), frame["species"], args["springback"], frame["section"].get("seed", 0), args["plies"])
    except ValueError as error:
        raise bad_args(str(error)) from error
    up = args.get("up")
    if up is None:
        towards = inward(path)
        up = towards if towards is not None else numpy.asarray(frame["up"], dtype=float)
    if not frame.get("straight"):
        frame["straight"] = {"path": frame["path"], "up": frame["up"]}
    frame["path"] = [list(map(float, point)) for point in path]
    frame["up"] = [float(value) for value in up]
    if args["plies"] > 1:
        frame["plies"] = args["plies"]
    store_frame(obj, frame)
    set_mesh(obj, shaped(frame))
    result = part_report(obj)
    result["bend"] = report
    return result


def bent_size(section, side):
    stations = section.get("stations")
    if not stations:
        return section[side]
    share = -1 if side == "thickness" else 1
    along = numpy.linspace(0.0, 1.0, SIZE_SAMPLES)
    shares = numpy.interp(along, [station[0] for station in stations], [station[share] for station in stations])
    return section[side] * float(numpy.median(shares))


def closed_bend(obj, frame, form, args):
    if frame.get("straight") or len(frame["path"]) != 2:
        raise bad_args(f"{args['name']} is already bent; bend a straight part into a ring")
    loop = form + [form[0]]
    straight = float(numpy.linalg.norm(numpy.asarray(frame["path"][-1]) - numpy.asarray(frame["path"][0])))
    around = sum(float(numpy.linalg.norm(b - a)) for a, b in zip(loop, loop[1:]))
    if around > straight * 1.02:
        raise bad_args(f"the blank is {straight:.3f} m long and the ring needs {around:.3f} m; cut a longer blank")
    up = numpy.asarray(args["up"], dtype=float) if args.get("up") else plane_normal(loop)
    flatwise = abs(float(numpy.dot(up / max(numpy.linalg.norm(up), 1e-12), plane_normal(loop)))) > 0.7
    across = bent_size(frame["section"], "width" if flatwise else "thickness")
    try:
        path, report = bend(loop, across, frame["species"], 0.0, frame["section"].get("seed", 0), closed=True)
    except ValueError as error:
        raise bad_args(str(error)) from error
    frame["straight"] = {"path": frame["path"], "up": frame["up"]}
    frame["path"] = [list(map(float, point)) for point in path[:-1]] + [list(map(float, path[0]))]
    frame["up"] = [float(value) for value in up]
    frame["closed"] = True
    store_frame(obj, frame)
    set_mesh(obj, shaped(frame))
    result = part_report(obj)
    result["bend"] = dict(report, closed=True, ring_length=round(around, 4), springback=0.0)
    return result


def plane_normal(loop):
    points = numpy.asarray(loop, dtype=float)
    centre = points.mean(axis=0)
    normal = numpy.zeros(3)
    for a, b in zip(points, points[1:]):
        normal += numpy.cross(a - centre, b - centre)
    return normal / max(numpy.linalg.norm(normal), 1e-12)
