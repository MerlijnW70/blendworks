from ..engine_build import make_engine
from ..limits_machines import (CRANK_CYCLE, ENGINE_BORE, ENGINE_DISPLACEMENT, ENGINE_REVOLUTIONS, ENGINE_ROD, ENGINE_STROKE, FEWEST_CYLINDERS, FEWEST_VALVES,
                               FRAMES_PER_TURN, HIGHEST_COMPRESSION, LEAST_FRAMES_PER_TURN, LOWEST_COMPRESSION, MOST_CYLINDERS, MOST_VALVES, NARROWEST_BANK, SMALLEST_DISPLACEMENT, SMALLEST_ENGINE_BORE, SMALLEST_ENGINE_STROKE, WIDEST_BANK)
from ....core.limits import FRACTION
from ....core.registry import command
from ....core.schema import CREATES, array, boolean, color, integer, number, ref, string, vector3


@command(
    "engine",
    "Build a working piston engine, inline or V, from bore, stroke, rod length, compression and firing order: cited proportions, parts joined as built, posed by crank angle.",
    {
        "name": ref(string("Name of the root empty; parts are named <name>_<part>."), "object", CREATES),
        "layout": string("inline: one bank; v: two banks at bank_angle.", ["inline", "v"], "inline"),
        "cylinders": integer("Cylinder count: 2 to 8 inline, 6 or 8 in a V.", FEWEST_CYLINDERS, MOST_CYLINDERS, 4),
        "bank_angle": number("V bank angle in degrees; default 90.", NARROWEST_BANK, WIDEST_BANK),
        "bore": number("Bore in metres; default from displacement and the cited bore/stroke ratio.", SMALLEST_ENGINE_BORE, ENGINE_BORE),
        "stroke": number("Stroke in metres; default bore over the cited bore/stroke ratio.", SMALLEST_ENGINE_STROKE, ENGINE_STROKE),
        "displacement": number("Swept volume in litres, used when bore or stroke is not given.", SMALLEST_DISPLACEMENT, ENGINE_DISPLACEMENT),
        "rod_length": number("Connecting rod centre distance in metres; default the cited rod/crank ratio.", 0.0, ENGINE_ROD, exclusive_minimum=0.0),
        "compression_ratio": number("Geometric compression ratio; sets the chamber and piston crown.", LOWEST_COMPRESSION, HIGHEST_COMPRESSION),
        "firing_order": array(integer("Cylinder number.", 1, MOST_CYLINDERS), "Firing order from cylinder 1; sets the crank throws. Default the usual order of the layout.",
                              FEWEST_CYLINDERS, MOST_CYLINDERS),
        "valves": integer("Valves per cylinder, 2 or 4, driven by two overhead cams per bank.", FEWEST_VALVES, MOST_VALVES, 4),
        "crank_angle": number("Crank angle in degrees that poses the engine; 0 is cylinder 1 at firing top dead centre.", 0.0, CRANK_CYCLE, 0.0),
        "cutaway": boolean("Cut the block, head and covers along a vertical plane through the crank axis, facing -Y, so the moving parts show.", False),
        "cut_color": color("Colour of the cut faces, linear RGB, as display cutaways paint them.", [0.6, 0.04, 0.02], False),
        "materials": boolean("Give every part its product material: cast and machined aluminium, forged steel, cast iron, paint, rubber.", True),
        "wear": number("Age of the engine, 0 new to 1 old: handling wear, dust in cavities and oil seeping from the gasket joints.", 0.0, FRACTION, 0.35),
        "revolutions": integer("Make a clip of this many crank turns from crank_angle, named <name>_run; 0 makes none.", 0, ENGINE_REVOLUTIONS, 0),
        "frames_per_turn": integer("Frames per crank turn in the clip.", LEAST_FRAMES_PER_TURN, FRAMES_PER_TURN, 48),
        "location": vector3("Where the engine's base centre stands, in metres.", [0.0, 0.0, 0.0]),
    },
    slow=True,
    plan=lambda args, state: plan_parts(args, state),
    family="shapes",
    intents=("a car engine", "an inline-four or V8 engine that runs", "a cutaway engine for display"),
    nearest=(("gear", "for one gear"), ("roller_chain", "for a chain on its own")),
)
def engine(ctx, args):
    return make_engine(ctx, args)[1]


FIXED_PARTS = ("crank_axis", "block", "crankshaft", "oil_pan", "timing_cover", "flywheel", "intake_manifold", "belt", "alternator")
BANK_PARTS = ("head", "cam_cover", "head_gasket", "exhaust_manifold")


def plan_parts(args, state):
    name = args.get("name", "engine")
    state.add("object", name)
    for part in FIXED_PARTS:
        state.add("object", f"{name}_{part}")
    for bank in range(2 if args.get("layout") == "v" else 1):
        for part in BANK_PARTS:
            state.add("object", f"{name}_{part}_{bank + 1}")
