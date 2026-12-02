import json
import os
import sys

import numpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "look"))

import look_metrics

BOUNDS = os.path.join(ROOT, "scripts", "look", "meadow-bounds.json")


def blades(seed):
    rng = numpy.random.default_rng(seed)
    image = numpy.zeros((270, 480, 3))
    image[:] = (0.18, 0.3, 0.1)
    for _ in range(2500):
        x, y = rng.integers(0, 480), rng.integers(0, 230)
        length = rng.integers(10, 40)
        tone = rng.uniform(0.4, 1.4)
        image[y:y + length, x] = numpy.clip(numpy.array([0.28, 0.45, 0.16]) * tone, 0.0, 1.0)
    return image


def flat():
    image = numpy.zeros((270, 480, 3))
    image[:] = (0.25, 0.4, 0.15)
    return image


def judged(image, bounds):
    references = [dict(reference, histogram=dense(reference["histogram"])) for reference in bounds["references"]]
    values, histogram = look_metrics.measures(image)
    checks = look_metrics.judged(values, histogram, bounds, references)
    return {"values": values, "failed": sorted(name for name, check in checks.items() if not check["ok"])}


def dense(entries):
    flat_histogram = numpy.zeros((len(look_metrics.L_BINS) - 1) * (len(look_metrics.AB_BINS) - 1) ** 2)
    for index, value in entries:
        flat_histogram[index] = value
    return flat_histogram


def main():
    with open(BOUNDS, encoding="utf-8") as handle:
        bounds = json.load(handle)
    first, again = judged(blades(4), bounds), judged(blades(4), bounds)
    report = {"deterministic": first["values"] == again["values"], "blades": first, "flat": judged(flat(), bounds),
              "sources": [reference["page_url"] for reference in bounds["references"]], "licences": [reference["licence"] for reference in bounds["references"]]}
    print("LOOK_CASES " + json.dumps(report))


main()
