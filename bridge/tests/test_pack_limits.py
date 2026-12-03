import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.core import commands, limit_base, limits
from blendworks_bridge.core.registry import COMMANDS
from blendworks_bridge.packs.forest import limits_woodland


def test_a_limit_a_pack_registers_is_listed_with_its_value_unit_kind_and_reason(bridge):
    described = {entry["name"]: entry for entry in bridge.ok("describe")["limits_table"]}
    assert described["woodland_stands"] == limits_woodland.MAX_STANDS.describe() == {
        "name": "woodland_stands", "value": 64, "unit": "stands", "kind": "protocol", "reason": "Stands described inline in one woodland call.",
    }
    assert sorted(described) == sorted(limit_base.LIMITS) and described == {entry["name"]: entry for entry in limits.table()}
    assert not hasattr(limits, "MAX_STANDS")


def test_a_limit_a_pack_registers_is_enforced_by_the_schema_that_names_it(bridge):
    stands = COMMANDS["woodland"].schema["properties"]["stands"]
    assert stands["maxItems"] == limits_woodland.MAX_STANDS and stands["x-limits"]["maxItems"] == "woodland_stands"
    message = bridge.refuse("woodland", "bad_args", ground=["Ground"], stands=[{"name": f"stand_{index}"} for index in range(65)])
    assert "64" in message, message


def test_each_pack_with_limits_registers_its_limit_modules_through_its_manifest(bridge):
    listed = {manifest["id"]: manifest.get("limits", []) for manifest in commands.manifests()}
    assert listed["cover"] == ["limits_meadow"] and listed["forest"] == ["limits_forest", "limits_woodland"] and listed["terrain"] == ["limits_fluvial", "limits_land", "limits_landform"]
    assert listed["render"] == ["limits_render"] and listed["materials"] == ["limits_layers", "limits_phenology", "limits_timber"]
    assert all(listed[pack] == [] for pack in ("modelling", "animation", "sky", "liquids", "trees", "rocks"))


run(globals())
