from .wood_bark import WEDGE_PROPERTY
from .wood_check_contact import MEET_REACH, TOLERANCES_SOURCE, TOUCH
from .wood_check_pairs import FLEXIBLE, FLEXIBLE_SOURCE, HARDWARE, TEXTILE, WOOD, Survey
from .wood_joinery_records import joints_of
from .wood_support import floor_of, floor_parts, load_path, resting_on, stability

MISFIT = 0.0005
NEAR_MISS = MEET_REACH
MEANINGS = {
    "open_joint": "the joint's faces stand apart where they should bear on each other: a visible gap that glue will not fill",
    "tight_joint": "the parts pass into each other inside the joint: the socket is too small for what goes in it",
    "found_joint": "the parts interlock by their shapes without a recorded joint (cut by a boolean or by hand); it is checked as a joint",
    "loose_fastener": "the fastener holds fewer than two parts: its head or point is clear of what it should fasten",
    "held_by_nothing": "no joint, fastener, glue or support under it holds this part: it falls off when the piece is built",
    "only_resting": "the part only rests on others under its own weight: it lifts off when the piece is carried or tipped; a maker would join or fasten it",
    "overlap": "the parts pass through each other outside any joint: solid wood cannot occupy the same space",
    "touching": "the parts touch outside any joint: unglued, they rub and creak; glue or fasten them if they are meant to hold",
    "near_miss": "the parts almost touch outside any joint: a gap a maker would close or open up",
    "separate_pieces": "the parts fall into groups that nothing joins: they are separate objects, not one piece",
    "tips_over": "the centre of mass lies outside the floor contacts: the piece falls over",
    "rocking_foot": "the foot stands clear of the floor while others touch it: the piece rocks onto it; trim the long feet or lengthen this one",
    "edge_foot": "the foot stands on an edge instead of its face: it rocks and dents the floor; level the foot so its face lies on the floor",
}


def finding(code, parts, **values):
    return dict({"code": code, "parts": sorted(parts), "meaning": MEANINGS[code]}, **values)


def mm(value):
    return round(value * 1000.0, 2)


def judged(entry):
    problems = []
    if (entry["gap"] or 0.0) > MISFIT:
        problems.append(finding("open_joint", [entry["host"], entry["member"]], gap_mm=mm(entry["gap"])))
    if entry["penetration"] > MISFIT:
        problems.append(finding("tight_joint", [entry["host"], entry["member"]], penetration_mm=mm(entry["penetration"])))
    return problems


def joint_entries(survey, recorded):
    entries, pairs = [], set()
    for joint in recorded:
        fit = survey.joint_fit(joint["host"], joint["member"])
        entries.append({"kind": joint["kind"], "host": joint["host"], "member": joint["member"], **fit})
        pairs.add(frozenset((joint["host"], joint["member"])))
    wedges = {name for obj in survey.objects.values() for name in str(obj.get(WEDGE_PROPERTY, "")).split(";") if name}
    for (a, b), found in sorted(survey.pairs.items()):
        if frozenset((a, b)) in pairs or survey.kinds[a] != WOOD or survey.kinds[b] != WOOD or not found["interlocked"]:
            continue
        wedged = bool({a, b} & wedges)
        entries.append({"kind": "wedge" if wedged else "interlock", "host": a, "member": b, "found": not wedged, **survey.joint_fit(a, b)})
        pairs.add(frozenset((a, b)))
    return entries, pairs


def fastener_entries(survey):
    entries = []
    for name in sorted(survey.surfaces):
        if survey.kinds[name] != HARDWARE:
            continue
        holds = sorted(other for other in survey.surfaces if other != name and survey.kinds[other] != TEXTILE and survey.engaged(name, other))
        entries.append({"name": name, "holds": holds, "fits": len(holds) >= 2})
    return entries


def contact_findings(survey, joined):
    found = []
    for (a, b), result in sorted(survey.pairs.items()):
        kinds = {survey.kinds[a], survey.kinds[b]}
        if frozenset((a, b)) in joined or HARDWARE in kinds:
            continue
        if result["penetration"] > MISFIT:
            found.append(finding("overlap", [a, b], depth_mm=mm(result["penetration"])))
        elif TEXTILE in kinds:
            continue
        elif result["touching"] and result["bearing_area"] > 0.0:
            found.append(finding("touching", [a, b], area_cm2=round(result["bearing_area"] * 1e4, 2)))
        elif not result["touching"] and result["nearest"] <= NEAR_MISS:
            found.append(finding("near_miss", [a, b], gap_mm=mm(result["nearest"])))
    return found


def links_of(survey, joined, fasteners):
    links = [tuple(pair) for pair in joined]
    links += [(entry["name"], other) for entry in fasteners for other in entry["holds"]]
    links += [(name, owner) for name, owner in survey.skins.items()]
    for (a, b), result in survey.pairs.items():
        if TEXTILE in (survey.kinds[a], survey.kinds[b]) and (result["interlocked"] or result["penetration"] > 0.0):
            links.append((a, b))
    return links


def assembly_report(parts):
    survey = Survey(parts)
    recorded = [joint for joint in joints_of(parts) if joint["host"] in survey.objects and joint["member"] in survey.objects]
    joints, joined = joint_entries(survey, recorded)
    fasteners = fastener_entries(survey)
    findings = [problem for entry in joints for problem in judged(entry)]
    findings += [finding("found_joint", [entry["host"], entry["member"]]) for entry in joints if entry.get("found")]
    findings += [finding("loose_fastener", [entry["name"]] + entry["holds"], holds=entry["holds"]) for entry in fasteners if not entry["fits"]]
    fastened = {frozenset((a, b)) for entry in fasteners for a in entry["holds"] for b in entry["holds"] if a != b}
    findings += contact_findings(survey, joined | fastened)
    floor = floor_of(survey.surfaces)
    standing = floor_parts(survey.surfaces, floor)
    names = sorted(survey.surfaces) + sorted(survey.skins)
    path = load_path(names, links_of(survey, joined, fasteners), resting_on(survey.pairs), standing)
    findings += [finding("held_by_nothing", [name]) for name in path["held_by_nothing"]]
    findings += [finding("only_resting", [entry["part"]] + entry["on"], on=entry["on"]) for entry in path["only_resting"]]
    if len(path["pieces"]) > 1:
        findings.append(finding("separate_pieces", [], groups=path["pieces"]))
    standing_report = stability(survey.objects, survey.surfaces, standing, floor)
    if not standing_report["stands"]:
        findings.append(finding("tips_over", standing, margin_mm=None if standing_report["margin"] is None else mm(standing_report["margin"])))
    findings += [finding("edge_foot", [foot["part"]], rise_mm=mm(foot["rise"])) for foot in standing_report["edge_feet"]]
    findings += [finding("rocking_foot", [foot["part"]], clear_mm=mm(foot["clear"])) for foot in standing_report["rocking"]]
    misfits = [entry for entry in joints if judged(entry)] + [entry for entry in fasteners if not entry["fits"]]
    return {"joints": joints, "fasteners": fasteners, "load_path": path, "stability": standing_report, "findings": findings, "misfits": misfits,
            "on_the_floor": standing, "tolerances": {"misfit": MISFIT, "touch": TOUCH, "near_miss": NEAR_MISS, "source": TOLERANCES_SOURCE,
                                                    "strand_thickness": FLEXIBLE, "strand_source": FLEXIBLE_SOURCE}}
