import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bridge", "judge"))

import resource

import judge_pass
import judge_render_stages
from judge_common import script_arguments, split_arguments

positional, options = split_arguments(script_arguments(), judge_pass.PASS_DEFAULTS)
asset, out_dir = positional[0], os.path.abspath(positional[1])
seen = {}


def limits():
    return {"addressSpace": list(resource.getrlimit(resource.RLIMIT_AS)), "data": list(resource.getrlimit(resource.RLIMIT_DATA)), "unlimited": resource.RLIM_INFINITY}


measure = judge_pass.STAGES["measure"]
probe = judge_render_stages.resolve_backend


def record(stage):
    seen[stage] = limits()
    path = os.path.join(out_dir, "limits.json")
    with open(path + ".part", "w", encoding="utf-8") as handle:
        json.dump(seen, handle)
    os.replace(path + ".part", path)


def measuring(context):
    record("measure")
    return measure(context)


def probing(backend, order):
    record("probe")
    return probe(backend, order)


judge_pass.STAGES["measure"] = measuring
judge_render_stages.resolve_backend = probing
judge_pass.run_pass(os.path.abspath(asset), out_dir, options)
