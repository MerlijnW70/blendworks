from ....core.errors import bad_args
from ....core.limits import MAX_LENGTH
from ....core.registry import command
from ....core.schema import EXISTS, names, number, ref, string
from ..wood_build import part_report, wood_part
from ..wood_joinery_trim import FIT_SOURCE, fit_end, level
from ..wood_joinery_shapes import refresh


@command(
    "wood_trim",
    "Cut wood parts to fit: trim or extend a member's end to end exactly on a host's face (its shoulders follow that face at any angle), or level leaning parts' feet flat on the floor.",
    {
        "names": names("Wood parts to cut: the members to fit to the host, or the parts whose feet to level."),
        "to": ref(string("Host part whose face the members' ends meet; omit to level feet on the floor instead."), "object", EXISTS),
        "end": string("Which end of each member meets the host.", ["start", "end"], "end"),
        "depth": number("How far past the host's face the end stops, parallel to that face, in metres (0: on the face, scribed to it).", 0.0, MAX_LENGTH, 0.0),
        "floor": number("Height of the floor the feet are levelled on, in metres.", -MAX_LENGTH, MAX_LENGTH, 0.0),
    },
    ["names"],
    family="shapes",
    intents=("cut the rail to fit between the legs", "level the splayed legs' feet to the floor", "trim the stretcher to end on the post's face"),
    nearest=(("wood_joint", "kind butt to also glue the member to the face"), ("trim", "for a mesh that is not wood")),
)
def wood_trim(ctx, args):
    parts = [wood_part(name) for name in args["names"]]
    if args.get("to") is None:
        report = {"levelled": [level(ctx, part, args["floor"]) for part in parts]}
    else:
        host = wood_part(args["to"])
        if host in parts:
            raise bad_args(f"{host.name} cannot be fitted to itself")
        fitted = []
        for part in parts:
            spot = fit_end(ctx, host, part, args["end"], args["depth"])
            fitted.append({"name": part.name, "moved": spot["moved"], "face": [round(v, 4) for v in spot["mouth"]]})
        report = {"fitted": fitted, "host": host.name, "source": FIT_SOURCE}
    for part in parts:
        refresh(part)
    report["parts"] = [part_report(part) for part in parts]
    return report
