import hashlib
import json

LONGEST_RECORDED = 256
MARK = "$array"


def compact(value):
    if isinstance(value, list):
        if len(value) > LONGEST_RECORDED:
            text = json.dumps(value, separators=(",", ":"))
            return {MARK: {"length": len(value), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "item": value[0]}}
        return [compact(item) for item in value]
    if isinstance(value, dict):
        return {key: compact(item) for key, item in value.items()}
    return value


def expanded(value):
    if isinstance(value, dict):
        if set(value) == {MARK}:
            return [value[MARK]["item"]] * value[MARK]["length"]
        return {key: expanded(item) for key, item in value.items()}
    if isinstance(value, list):
        return [expanded(item) for item in value]
    return value



def write_plans(plans, handle):
    names = sorted(plans)
    rows = []
    for name in names:
        calls = ",\n  ".join(json.dumps(call, separators=(",", ":"), sort_keys=True) for call in plans[name])
        rows.append(f" {json.dumps(name)}: [\n  {calls}\n ]")
    handle.write("{\n" + ",\n".join(rows) + "\n}\n")
