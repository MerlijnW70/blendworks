"""Builds a completed place plan with the builder of its kind and returns the shots, the traced objects and the render profile."""

import hashlib
import json

from . import land_build, place_stages, room_build, studio_build
from .place_calls import Calls

RENDER_PROFILES = {
    "test": {"width": 320, "height": 180, "samples": 16, "device": "cpu"},
    "preview": {"width": 640, "height": 360, "samples": 32, "device": "auto"},
    "final": {"width": 1600, "height": 900, "samples": 256, "device": "auto"},
}


BUILDERS = {"landscape": land_build, "interior": room_build, "studio": studio_build}


def stages_of(plan):
    return place_stages.describe(BUILDERS[plan["kind"]].stages(plan))


def object_hash(objects):
    text = json.dumps(objects, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build(ctx, plan):
    calls = Calls(ctx)
    site, report = BUILDERS[plan["kind"]].build(calls, plan)
    objects = calls.traced()
    return {
        "shots": site.shots,
        "render": dict(RENDER_PROFILES[plan["quality"]]),
        "objects": objects,
        "object_hash": object_hash(objects),
        "report": report,
        "commands": calls.log,
    }
