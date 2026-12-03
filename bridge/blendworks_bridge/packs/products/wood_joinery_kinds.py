from ..modelling.refusals import ARGUMENT, refusal
from .wood_grain import write_grain
from .wood_joinery import fit_of
from .wood_joinery_box import dovetail
from .wood_joinery_housing import groove, housing
from .wood_joinery_panel import breadboard, edge, glued
from .wood_joinery_records import record
from .wood_joinery_trim import FIT_SOURCE, fit_end
from .wood_joint_refill import refilled

STYLES = {"dovetail": ("through", "half_blind"), "housing": ("through", "stopped"), "edge": ("plain", "tongue", "spline")}
NEW_KINDS = ("dovetail", "housing", "groove", "rebate", "edge", "breadboard", "butt")
SOURCES = {
    "butt": "a butt joint: the member's end cut square to the face it meets, glued and screwed or nailed (Joyce, The Technique of Furniture Making, 1970)",
}


def butt(ctx, host, member, args):
    spot = fit_end(ctx, host, member, args["end"])
    record(host, member, {"kind": "butt", "mouth": list(spot["mouth"]), "radius": 0.0})
    return {"moved": spot["moved"], "source": SOURCES["butt"], "fit_source": FIT_SOURCE, "fit": fit_of(host, member)}


def panel_joint(kind):
    def cut_panel(ctx, host, member, args):
        return groove(ctx, host, glued(member), args, kind)
    return cut_panel


MAKERS = {"dovetail": dovetail, "housing": housing, "groove": panel_joint("groove"), "rebate": panel_joint("rebate"), "edge": edge, "breadboard": breadboard, "butt": butt}


def checked_style(args):
    style = args.get("style")
    allowed = STYLES.get(args["kind"])
    if style is not None and (allowed is None or style not in allowed):
        raise refusal(ARGUMENT, f"a {args['kind']} joint takes no style {style}", at="style", got=style,
                      required=", ".join(allowed) if allowed else f"no style for {args['kind']}", hint="leave style out for the default")


def new_kind(ctx, host, member, args):
    checked_style(args)
    report = {"kind": args["kind"], "host": host.name, "member": member.name}
    refills = refilled(ctx, host)
    if refills:
        report["refilled"] = refills
    report.update(MAKERS[args["kind"]](ctx, host, member, args))
    for part in [host] + glued(member):
        write_grain(part)
    return report
