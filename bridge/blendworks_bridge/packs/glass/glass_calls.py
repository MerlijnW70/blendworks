from ...core.registry import COMMANDS
from ...core.schema import validate


def run(ctx, command, **args):
    entry = COMMANDS[command]
    return entry.run(ctx, validate(entry.schema, args))
