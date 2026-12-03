"""The compose_place command: complete a place plan from rules, report its gaps, and build the whole place in dependency order."""

from .. import place_build
from ..place_catalog import catalog
from ..place_complete import complete
from ..place_schema import PLAN, extent_problems
from ....core.registry import COMMANDS, command
from ....core.schema import string

ACTIONS = ("build", "complete", "catalog")


def plan_place(args, state):
    if args["action"] == "build":
        state.clear()
        state.unknown()


def rules(args):
    return extent_problems(args["plan"])


@command(
    "compose_place",
    "Describe a place (type, location, season, time, weather, elements, camera) and get the whole scene built from rules, with every decision and gap.",
    {
        "plan": PLAN,
        "action": string("build composes the scene; complete only returns the completed plan and the gaps; catalog lists what the packs can build.",
                         ACTIONS, "build"),
    },
    ["plan"],
    destructive=True,
    slow=True,
    family="scene",
    intents=("build a whole scene from a description of a place", "compose a landscape, a room or a studio", "what can the packs build"),
    nearest=(("new_scene", "to start an empty scene and build it call by call"), ("compose_camera", "to stand one camera in a scene you built"),
             ("photo_studio", "to put a calibrated studio around objects you already built")),
    plan=plan_place,
    rules=rules,
)
def compose_place(ctx, args):
    found = catalog(COMMANDS)
    if args["action"] == "catalog":
        return found
    completed, gaps = complete(args["plan"], found)
    if args["action"] == "complete":
        return {"plan": completed, "gaps": gaps, "stages": place_build.stages_of(completed) if completed["place"] else []}
    if completed["place"] is None:
        return {"plan": completed, "gaps": gaps, "built": False}
    built = place_build.build(ctx, completed)
    return {"plan": completed, "gaps": gaps, **built}
