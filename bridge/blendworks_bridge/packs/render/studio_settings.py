from ...core.errors import bad_args

PAPER = "paper"
SETTINGS = (PAPER, "room")
AUTO_FLOOR = "auto"
FLOORS = (AUTO_FLOOR, "old_oak", "old_pine", "oak", "ash", "walnut")
WALL_COLOUR = [0.6, 0.58, 0.54]
SETTING_HELP = ("paper: a seamless paper sweep, a catalogue packshot; room: the object standing on a lived-in wooden floor before a painted wall "
                "with a skirting board, lit from the side as by a window with the room's own bounce, which reads as a photograph taken in a home "
                "or a museum rather than a 3D render (best for furniture and anything that stands on a floor)")
BUILDERS = {}
SET_PARTS = []


def register(name, builder, parts):
    BUILDERS[name] = builder
    for part in parts:
        if part not in SET_PARTS:
            SET_PARTS.append(part)


def builder_of(name):
    if name not in BUILDERS:
        raise bad_args(f"the {name} setting is not available: its pack is not loaded")
    return BUILDERS[name]
