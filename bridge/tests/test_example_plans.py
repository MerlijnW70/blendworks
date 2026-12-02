import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run
from plan_arrays import LONGEST_RECORDED, MARK, expanded

HERE = os.path.dirname(os.path.abspath(__file__))
PLANS = os.path.join(HERE, "fixtures", "example_plans.json")
EXAMPLES = os.path.join(HERE, "..", "..", "scenes")


def load():
    with open(PLANS, encoding="utf-8") as handle:
        return json.load(handle)


def read(name):
    with open(os.path.join(EXAMPLES, name), encoding="utf-8") as handle:
        return handle.read()


def test_every_example_is_recorded(bridge):
    """Every example that drives the bridge is recorded; helper modules such as character_models.py are not."""
    scripts = {name for name in os.listdir(EXAMPLES) if name.endswith(".py") and "Handler(" in read(name)}
    plans = load()
    assert scripts <= set(plans), sorted(scripts - set(plans))
    assert all(len(plans[name]) >= 3 for name in scripts), {name: len(plans[name]) for name in scripts}


def long_lists(value):
    if isinstance(value, list):
        return [len(value)] * (len(value) > LONGEST_RECORDED) + [found for item in value for found in long_lists(item)]
    if isinstance(value, dict):
        if set(value) == {MARK}:
            return []
        return [found for item in value.values() for found in long_lists(item)]
    return []


def compacted(value):
    if isinstance(value, dict):
        return [value[MARK]] if set(value) == {MARK} else [found for item in value.values() for found in compacted(item)]
    if isinstance(value, list):
        return [found for item in value for found in compacted(item)]
    return []


def test_long_arrays_are_recorded_by_length_and_hash(bridge):
    plans = load()
    assert not [name for name, calls in plans.items() for call in calls if long_lists(call["args"])]
    entries = [entry for calls in plans.values() for call in calls for entry in compacted(call["args"])]
    assert entries and all(entry["length"] > LONGEST_RECORDED and len(entry["sha256"]) == 64 for entry in entries)


def test_validate_finds_no_problem_in_a_call_that_ran(bridge):
    """Every example script, replayed as one plan from an empty scene: validate reports a problem only on calls that
    really failed when the script ran (bridge/tests/record_plans.py records them)."""
    false = {}
    for name, recorded in sorted(load().items()):
        calls = [{"cmd": call["cmd"], "args": expanded(call["args"])} for call in recorded]
        result = bridge.ok("validate", calls=calls, from_scene=False)
        wrong = [problem for problem in result["problems"] if problem["call"] is None or recorded[problem["call"]]["ok"]]
        if wrong:
            false[name] = [(p["call"], p["cmd"], p["argument"], p["message"][:160]) for p in wrong[:5]]
        assert result["ran"] == 0
    assert not false, json.dumps(false, indent=1)


run(globals())
