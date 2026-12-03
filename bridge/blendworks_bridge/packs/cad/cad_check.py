import time

import numpy

from .cad_native import pair_table
from .cad_stability import stability
from .cad_vocabulary import OVERLAP_KINDS, density, flexible

TOUCH = 0.001
VISIBLE_OVERLAP = 50e-9
GROUND_BAND = 0.002
FINEST_CELL = 0.0004
ROWS_PER_PAIR = 4096
REACH = 0.01
TOLERANCES_SOURCE = ("plausible, not engineering-grade: parts within 1 mm touch, overlaps under 50 mm3 are invisible slop at arm's length, "
                     "and parts within 2 mm of the lowest point stand on the ground")
MEANINGS = {
    "invalid_solid": "the solid is broken (open shell, self-intersection or no volume): OpenCascade cannot trust its volume or contacts",
    "overlap": "the parts pass visibly into each other without a press fit, thread or interference fit between them",
    "floating": "no chain of touching parts links this part to the ground: it hangs in the air",
    "tips_over": "the centre of mass lies outside the feet's footprint on the ground: the object falls over",
    "no_feet": "nothing rigid touches the ground: the object lies on flexible parts only",
    "declared_apart": "a declared connection joins parts that do not touch: move them together or drop the connection",
}
FAILING = ("invalid_solid", "overlap", "floating", "tips_over", "no_feet")


def finding(code, parts, **values):
    return dict({"code": code, "parts": sorted(parts), "meaning": MEANINGS[code]}, **values)


def pairs_of(count):
    return [(a, b) for a in range(count) for b in range(a + 1, count)]


def contacts(records, meshes):
    table = pair_table(meshes, REACH, FINEST_CELL, ROWS_PER_PAIR)
    found = {}
    for (a, b), (distance, volume, _) in zip(pairs_of(len(records)), table):
        if distance <= REACH or volume > 0.0:
            found[(a, b)] = {"distance": float(distance), "overlap": float(volume)}
    return found


def declared(connections):
    kinds = {}
    for entry in connections:
        kinds.setdefault(frozenset((entry["a"], entry["b"])), set()).add(entry["kind"])
    return kinds


def overlap_findings(names, found, kinds):
    out = []
    for (a, b), entry in sorted(found.items()):
        allowed = kinds.get(frozenset((names[a], names[b])), set()) & OVERLAP_KINDS
        if entry["overlap"] > VISIBLE_OVERLAP and not allowed:
            out.append(finding("overlap", [names[a], names[b]], mm3=round(entry["overlap"] * 1e9, 1)))
    return out


def touching(found):
    return {pair for pair, entry in found.items() if entry["distance"] <= TOUCH or entry["overlap"] > 0.0}


def grounded(records, meshes):
    ground = min(float(vertices[:, 2].min()) for vertices, _ in meshes)
    on_ground = [index for index, (vertices, _) in enumerate(meshes) if float(vertices[:, 2].min()) <= ground + GROUND_BAND]
    return ground, on_ground


def floating_parts(count, links, on_ground):
    neighbours = {index: set() for index in range(count)}
    for a, b in links:
        neighbours[a].add(b)
        neighbours[b].add(a)
    seen, stack = set(on_ground), list(on_ground)
    while stack:
        for other in neighbours[stack.pop()]:
            if other not in seen:
                seen.add(other)
                stack.append(other)
    return sorted(set(range(count)) - seen)


def apart_findings(names, found, connections):
    index = {name: position for position, name in enumerate(names)}
    out = []
    for entry in connections:
        a, b = sorted((index[entry["a"]], index[entry["b"]]))
        near = found.get((a, b))
        if near is None or (near["distance"] > TOUCH and near["overlap"] <= 0.0):
            out.append(finding("declared_apart", [entry["a"], entry["b"]], kind=entry["kind"], gap_mm=None if near is None else round(near["distance"] * 1000.0, 2)))
    return out


def masses(records):
    weights = numpy.array([record["volume"] * density(record["material"]) for record in records])
    centres = numpy.array([record["centre"] for record in records], dtype=float)
    total = float(weights.sum())
    centre = (weights[:, None] * centres).sum(axis=0) / total if total > 0.0 else centres.mean(axis=0)
    return total, centre


def plausibility(records, meshes, connections):
    began = time.perf_counter()
    names = [record["name"] for record in records]
    findings = [finding("invalid_solid", [record["name"]]) for record in records if not record["valid"] or record["volume"] <= 0.0]
    found = contacts(records, meshes)
    paired = time.perf_counter()
    findings += overlap_findings(names, found, declared(connections))
    ground, on_ground = grounded(records, meshes)
    findings += [finding("floating", [names[index]]) for index in floating_parts(len(records), touching(found), on_ground)]
    mass, centre = masses(records)
    feet = [index for index in on_ground if not flexible(names[index])]
    standing = stability(meshes, feet, ground, GROUND_BAND, centre)
    if not feet:
        findings.append(finding("no_feet", [names[index] for index in on_ground]))
    elif not standing["stands"]:
        findings.append(finding("tips_over", [names[index] for index in feet], margin_mm=standing["margin_mm"]))
    warnings = apart_findings(names, found, connections)
    return {
        "plausible": not any(entry["code"] in FAILING for entry in findings),
        "findings": findings,
        "warnings": warnings,
        "mass_kg": round(mass, 3),
        "centre_of_mass": [round(float(value), 4) for value in centre],
        "feet": [names[index] for index in feet],
        "not_feet": [names[index] for index in on_ground if flexible(names[index])],
        "contacts": len(touching(found)),
        "seconds": {"pairs": round(paired - began, 3), "total": round(time.perf_counter() - began, 3)},
        "tolerances": {"touch_mm": TOUCH * 1000.0, "visible_overlap_mm3": VISIBLE_OVERLAP * 1e9, "ground_band_mm": GROUND_BAND * 1000.0, "source": TOLERANCES_SOURCE},
    }
