from ....core.errors import bad_args
from ....core.registry import COMMANDS, command
from ....core.schema import CREATES, ref, string, vector3
from ....core.util import require_free_name
from ..glass_calls import run
from ..glass_recipes import calls, load, recipe_names


def plan_glass_recipe(args, state):
    state.add("object", args["name"])


@command(
    "glass_recipe",
    "Replay a glass recipe: the glass_ tool calls that make a piece (a winged goblet, a cased vase, a cut crystal bowl), as a design to start from.",
    {
        "recipe": string("Recipe to replay.", recipe_names()),
        "name": ref(string("Name of the new glass piece."), "object", CREATES),
        "location": vector3("Where the piece stands, in metres.", [0.0, 0.0, 0.0]),
    },
    ["recipe", "name"],
    slow=True,
    plan=plan_glass_recipe,
    family="glass",
    intents=("make a Venetian goblet from its recipe", "replay the cased vase recipe", "build the cut crystal bowl"),
    nearest=(("glass_gather", "to make a new design step by step"),),
)
def glass_recipe(ctx, args):
    require_free_name(args["name"])
    recipe = load(args["recipe"])
    results = []
    for tool, call_args in calls(recipe, args["name"], args["location"]):
        if tool not in COMMANDS:
            raise bad_args(f"{args['recipe']} calls {tool}, which this bridge does not have")
        try:
            results.append(run(ctx, tool, **call_args))
        except Exception as error:
            raise bad_args(f"{args['recipe']} call {len(results) + 1} {tool}: {error}") from error
    last = results[-1]
    return {"recipe": args["recipe"], "title": recipe["title"], "calls": len(results), "name": last["name"], "closed": last["closed"],
            "steps": [step["tool"] for step in recipe["calls"]]}
