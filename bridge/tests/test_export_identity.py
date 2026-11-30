import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from export_identity_scenes import exported

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "export_identity.json")


def test_exports_through_the_core_hooks_match_the_bytes_and_replies_recorded_before_the_hooks(bridge):
    with open(FIXTURE, encoding="utf-8") as handle:
        recorded = json.load(handle)
    found = exported(bridge)
    assert sorted(found) == sorted(recorded)
    for path, entry in recorded.items():
        assert found[path]["sha256"] == entry["sha256"], path
        assert json.dumps(found[path]["reply"]) == json.dumps(entry["reply"]), (path, found[path]["reply"])


run(globals())
