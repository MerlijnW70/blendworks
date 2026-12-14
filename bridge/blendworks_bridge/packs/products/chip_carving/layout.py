import math

from ..limits_wood import CHIP_ANGLE, CHIP_LEAST_ANGLE
from .chips import is_degenerate, solid, tilted
from .motifs import border, free_chip
from .rosettes import rosette

KINDS = {"border": border, "rosette": rosette, "chip": free_chip}
NEEDS = {"border": ("start", "end"), "rosette": ("centre", "radius"), "chip": ("corners",)}


def label(index, element):
    return f"elements[{index}] ({element['kind']})"


def element_problems(index, element):
    where = f"args.elements[{index}]"
    problems = [{"argument": f"{where}.{field}", "value": None, "message": f"{where}.{field} is required for a {element['kind']}"}
                for field in NEEDS[element["kind"]] if field not in element]
    if problems:
        return problems
    if element["kind"] == "border" and math.dist(element["start"], element["end"]) < element["pitch"]:
        problems.append({"argument": f"{where}.end", "value": element["end"],
                         "message": f"{where} is shorter than one pitch ({element['pitch']} m), so not one repeat fits"})
    if element["kind"] == "chip" and abs(cross_area(element["corners"])) < 1e-10:
        problems.append({"argument": f"{where}.corners", "value": element["corners"], "message": f"{where}.corners lie on one line, so they enclose no chip"})
    return problems


def cross_area(corners):
    (ax, ay), (bx, by), (cx, cy) = corners
    return ((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) / 2.0


def layout_rules(args):
    problems = []
    for index, element in enumerate(args.get("elements", [])):
        problems += element_problems(index, element)
    return problems


def laid_out(args, face):
    made, kinds = [], []
    for index, element in enumerate(args["elements"]):
        kinds.append(element["kind"])
        for number, chip in enumerate(KINDS[element["kind"]](element)):
            angle = min(max(tilted(args["angle"], args["hand"], args["seed"], index, number), CHIP_LEAST_ANGLE), CHIP_ANGLE)
            entry = solid(chip, face, angle)
            entry["element"] = index
            made.append(entry)
    return made, kinds


def degenerate(made, elements):
    for entry in made:
        if is_degenerate(entry):
            return label(entry["element"], elements[entry["element"]])
    return None


def summary(made, elements):
    report = []
    for index, element in enumerate(elements):
        own = [entry for entry in made if entry["element"] == index]
        angles = [entry["angle"] for entry in own]
        report.append({"element": index, "kind": element["kind"], "chips": len(own), "deepest": round(max(entry["depth"] for entry in own), 5),
                       "angle": round(sum(angles) / len(angles), 2), "angles": [round(min(angles), 2), round(max(angles), 2)]})
    return report
