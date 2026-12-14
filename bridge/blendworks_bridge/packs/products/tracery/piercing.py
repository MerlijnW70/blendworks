from ..wood_build import mesh_volume, part_report, wood_part
from ..wood_grain import frame_of, write_grain
from ..carving_common.openings import earlier_carving, too_close
from ..carving_common.tidy import positions, tidy_object
from ..wood_joinery import cut, temporary
from .board import Board
from .curves import loop_area, polygon
from .cutter import cutter, profile_depth
from .layout import checked, contains, nearest_on
from .limits import LEAST_BAR
from .patterns import outline, tracery
from .sources import BAR_SHARE, EDGE_SOURCES, LAND, PATTERN_SOURCES, SHORT_GRAIN

PATTERNS = ("trefoil", "quatrefoil", "cinquefoil", "wheel", "rose")
BOARDS = ("board", "sawn")
TRACERY_FIELDS = ("centre", "radius", "pattern")


def straight_board(name):
    part = wood_part(name)
    frame = frame_of(part)
    kind = frame["section"]["kind"]
    if kind not in BOARDS:
        raise ValueError(f"{name} is a {kind} part; only a straight board from wood_stock or wood_saw can be pierced")
    if frame.get("straight") or len(frame["path"]) != 2:
        raise ValueError(f"{name} is bent; pierce a board while it is straight")
    return part, frame


def lights_of(index, opening):
    label = f"opening {index}"
    if opening["kind"] == "outline":
        if not opening.get("points"):
            raise ValueError(f"{label} is an outline and needs points")
        bar = opening.get("bar") or float(LEAST_BAR)
        return [{"name": label, "opening": index, "loop": outline(opening["points"]), "bar": bar, "outline": True}], bar
    missing = [field for field in TRACERY_FIELDS if opening.get(field) is None]
    if missing:
        raise ValueError(f"{label} is tracery and needs {', '.join(missing)}")
    bar = opening.get("bar") or max(BAR_SHARE["value"] * opening["radius"], float(LEAST_BAR))
    if bar * 2.0 >= opening["radius"]:
        raise ValueError(f"{label}: a {bar * 1000:.1f} mm bar leaves no room in a circle of {opening['radius'] * 1000:.1f} mm radius")
    spec = dict(opening, bar=bar)
    try:
        made = tracery(spec)
    except (ValueError, IndexError) as error:
        raise ValueError(f"{label}: {error}") from error
    return [{"name": f"{label} {name}", "opening": index, "loop": loop, "bar": bar, "outline": False} for name, loop in made], bar


def joint_check(board, outer, lights):
    for joint in board.joints(outer):
        for light in lights:
            inside = contains(light["polygon"], joint["points"]).any()
            if inside or nearest_on(joint["points"], light["polygon"])[0].min() < light["bar"]:
                raise ValueError(f"{light['name']} reaches {joint['name']}; keep it {light['bar'] * 1000:.1f} mm away")


def carving_check(part, board, holes, lights):
    carved = earlier_carving(part, board, [hole["polygon"] for hole in holes])
    for light in lights:
        near = too_close(light["polygon"], [plan for _, plan in carved], light["bar"])
        if near is not None:
            raise ValueError(f"{light['name']} comes within {near[1] * 1000:.1f} mm of carving already cut into the {carved[near[0]][0]} face; "
                             f"keep it {light['bar'] * 1000:.1f} mm away")


def rounded_bar(entry):
    return {"width": round(entry["width"], 5), "between": entry["between"], "at": [round(value, 4) for value in entry["at"]], "across_grain": entry["across_grain"]}


def pierce(ctx, args):
    part, frame = straight_board(args["name"])
    lights, openings = [], []
    for index, opening in enumerate(args["openings"]):
        made, bar = lights_of(index, opening)
        for light in made:
            light["polygon"] = polygon(light["loop"])
        lights += made
        area = sum(loop_area(light["loop"]) for light in made)
        openings.append({"index": index, "kind": opening["kind"], "pattern": opening.get("pattern"), "bar": round(bar, 5), "lights": len(made), "area": round(float(area), 8),
                         "source": PATTERN_SOURCES[opening.get("pattern") or "outline"]})
    board = Board(part, frame)
    edge, size = args["edge"], args["size"]
    if edge != "square" and profile_depth(edge, size) > board.thickness - LAND["value"]:
        raise ValueError(f"a {size * 1000:.1f} mm {edge} edge needs a board over {(profile_depth(edge, size) + LAND['value']) * 1000:.1f} mm thick")
    outer, holes = board.outline_and_holes()
    joint_check(board, outer, lights)
    narrowest, fragile = checked(lights, outer, holes, board.thickness, edge, size)
    carving_check(part, board, holes, lights)
    name = f"{part.name}__pierce"
    tool = temporary(ctx, name, cutter([light["loop"] for light in lights], edge, size, board.surface, board.matrix))
    tool.matrix_world = part.matrix_world.copy()
    before = positions(part.data)
    cut(ctx, part.name, name, keep=False)
    tidy_object(part, before)
    write_grain(part)
    if not mesh_volume(part)[1]:
        raise RuntimeError(f"piercing {part.name} left its mesh open")
    report = part_report(part)
    report["pierce"] = {
        "openings": openings,
        "area": round(float(sum(opening["area"] for opening in openings)), 8),
        "narrowest_bar": rounded_bar(narrowest),
        "fragile": [rounded_bar(entry) for entry in fragile],
        "edge": {"kind": edge, "size": size if edge != "square" else 0.0, "source": EDGE_SOURCES[edge]},
        "source": {"short_grain": SHORT_GRAIN["source"], "bar": BAR_SHARE["source"], "land": LAND["source"]},
    }
    return report
