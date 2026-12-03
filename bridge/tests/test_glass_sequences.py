import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import math
import random

from harness import run

HOT_STEPS = ("glass_blow", "glass_blow", "glass_shape", "glass_shape", "glass_open", "glass_pull", "glass_twist", "glass_case", "glass_mould")
SEQUENCES = 30
STEPS = 6
KEPT_SHARE = 0.5


def sampled(rng, schema):
    if "enum" in schema:
        return rng.choice(schema["enum"])
    kind = schema.get("type")
    if kind == "number":
        low = schema.get("minimum", schema.get("exclusiveMinimum", 0.0))
        high = schema.get("maximum", low + 1.0)
        if low > 0.0 and high / low > 50.0:
            return math.exp(rng.uniform(math.log(low), math.log(high)))
        return rng.uniform(low, high)
    if kind == "integer":
        return rng.randint(schema.get("minimum", 0), min(schema.get("maximum", 10), 50))
    if kind == "boolean":
        return rng.random() < 0.5
    return None


def random_args(rng, bridge, command):
    properties = bridge.handler.registry.get(command).schema.get("properties", {})
    args = {"name": "piece"}
    for key, schema in properties.items():
        if key in ("name", "timeout_seconds") or rng.random() > KEPT_SHARE:
            continue
        value = sampled(rng, schema)
        if value is not None:
            args[key] = value
    if command == "glass_blow" and not any(key in args for key in ("diameter", "volume", "length")):
        args["diameter"] = rng.uniform(0.03, 0.2)
    if command == "glass_mould":
        radius = rng.uniform(0.01, 0.08)
        args["profile"] = [[0.001, 0.0], [radius, 0.01], [radius, rng.uniform(0.05, 0.3)]]
    return args


def test_random_hot_working_ends_in_a_result_or_a_validation_message(bridge):
    crashes = []
    for seed in range(SEQUENCES):
        rng = random.Random(seed)
        bridge.ok("new_scene")
        gather = random_args(rng, bridge, "glass_gather")
        gather.setdefault("glass", "soda_lime")
        if not bridge.call("glass_gather", **gather)["ok"]:
            continue
        for _ in range(STEPS):
            command = rng.choice(HOT_STEPS)
            args = random_args(rng, bridge, command)
            reply = bridge.call(command, **args)
            if not reply["ok"] and reply["error"]["code"] != "bad_args":
                crashes.append((seed, command, args, reply["error"]["message"]))
    assert not crashes, crashes[:3]


if __name__ == "__main__":
    run(globals())
