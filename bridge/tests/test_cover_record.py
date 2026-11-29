import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from cover_record_helpers import RECORD, build, digest, recorded_arrays

SEARCHED_BUDGET = 6000
RECORD_VARIABLE = "BLENDWORKS_RECORD_COVER"


def test_the_cover_instances_and_fields_equal_the_recorded_set(bridge):
    reply = build(bridge, SEARCHED_BUDGET)
    assert reply["falloff"]["near"] < reply["falloff"]["asked_near"], reply["falloff"]
    found = digest(recorded_arrays(reply))
    if os.environ.get(RECORD_VARIABLE) == "1":
        with open(RECORD, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(found, handle, indent=1, sort_keys=True)
            handle.write("\n")
        return
    with open(RECORD, encoding="utf-8") as handle:
        recorded = json.load(handle)
    assert sorted(found) == sorted(recorded), (sorted(found), sorted(recorded))
    changed = sorted(key for key in recorded if found[key] != recorded[key])
    assert not changed, f"{len(changed)} arrays differ from the recorded set: {', '.join(changed)}"


run(globals())
