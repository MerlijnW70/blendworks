import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.core.commands import manifests
from blendworks_bridge.core.registry import COMMANDS
from blendworks_bridge.packs.places import place_rules
from blendworks_bridge.packs.places.place_catalog import catalog
from blendworks_bridge.packs.places.place_stages import Stage, ordered

VARIED = [
    ({"place": "lake"}, []),
    ({"place": "pond", "season": "autumn", "time": "morning", "location": {"latitude": 48.0}}, []),
    ({"place": "woodland", "time": "dusk", "weather": "light_rain", "elements": [{"what": "a stream through the wood"}, {"what": "ferns"}]},
     [("element", "ferns", "no alternative")]),
    ({"place": "workshop", "elements": [{"what": "a workbench"}, {"what": "the inline-4 engine on the workbench"}]}, [("element", "a workbench", "table")]),
    ({"place": "street", "elements": [{"what": "a lamp post"}, {"what": "parked cars"}]},
     [("place", "street", "valley"), ("element", "a lamp post", "no alternative"), ("element", "parked cars", "no alternative")]),
    ({"place": "coast", "elements": [{"what": "waves on the sea"}, {"what": "a lighthouse"}]},
     [("place", "coast", "lake"), ("element", "waves on the sea", "lake"), ("element", "a lighthouse", "no alternative")]),
    ({"place": "meadow", "season": "winter", "weather": "snow", "elements": [{"what": "a snowman"}, {"what": "oak"}]},
     [("weather", "snow", "overcast"), ("element", "a snowman", "no alternative")]),
    ({"place": "machine", "elements": [{"what": "a car"}]}, [("element", "a car", "engine")]),
    ({"place": "kitchen", "elements": [{"what": "a table with a teapot"}, {"what": "a stairs"}]},
     [("element", "a teapot", "no alternative"), ("element", "a stairs", "no alternative")]),
    ({"place": "spaceship", "time": "teatime"}, [("place", "spaceship", "no alternative")]),
]


def complete(bridge, plan):
    return bridge.ok("compose_place", plan=plan, action="complete")


def test_the_plan_schema_takes_only_the_place_type_and_refuses_bad_fields(bridge):
    assert complete(bridge, {"place": "meadow"})["plan"]["place"] == "meadow"
    bridge.refuse("compose_place", "bad_args", plan={})
    bridge.refuse("compose_place", "bad_args", plan={"place": "lake", "seed": -1})
    bridge.refuse("compose_place", "bad_args", plan={"place": "lake", "quality": "draft"})
    bridge.refuse("compose_place", "bad_args", plan={"place": "lake", "extent": 10.0})
    bridge.refuse("compose_place", "bad_args", plan={"place": "lake", "elements": [{"where": "on the table"}]})


def test_completion_fills_every_field_and_names_the_rule_that_chose_it(bridge):
    plan = complete(bridge, {"place": "pond"})["plan"]
    for field in ("place", "location.climate", "location.latitude", "season", "date", "time", "sun", "weather", "phenology", "camera.views",
                  "camera.mood", "quality", "seed", "elements", "species", "extent"):
        assert field in plan["rules"], field
    assert plan["location"] == {"latitude": 52.0, "longitude": 0.0, "climate": "temperate"}
    assert plan["season"] == "summer" and plan["date"] == "2026-07-10" and plan["phenology"] == {"date": "2026-07-10", "latitude": 52.0, "climate": "temperate"}
    assert plan["sun"] == {"time_of_day": "afternoon"}
    assert plan["extent"] == place_rules.LANDSCAPE_RULES["pond"]["extent"]
    assert plan["camera"]["views"] == place_rules.LANDSCAPE_RULES["pond"]["views"]
    assert plan["species"]["near"] == place_rules.CLIMATE_RULES["temperate"]["trees"]
    assert plan["cover"] == place_rules.CLIMATE_RULES["temperate"]["cover"]
    assert {item["element"] for item in plan["elements"]} >= {"reeds", "shore stones", "copses"}


def test_climate_follows_the_latitude_and_the_season_the_date(bridge):
    plan = complete(bridge, {"place": "meadow", "location": {"latitude": 64.0}, "date": "2026-01-05", "time": "10:30"})["plan"]
    assert plan["location"]["climate"] == "boreal" and plan["rules"]["location.climate"] == "climate band of the latitude"
    assert plan["season"] == "winter" and plan["species"]["near"] == place_rules.CLIMATE_RULES["boreal"]["trees"]
    assert plan["sun"] == {"date": "2026-01-05", "time": "10:30", "latitude": 64.0, "longitude": 0.0}
    south = complete(bridge, {"place": "meadow", "location": {"latitude": -35.0}, "season": "summer"})["plan"]
    assert south["date"].endswith(place_rules.SEASON_RULES["winter"]["date"])
    assert south["sun"]["latitude"] == -35.0


def test_named_species_narrow_the_trees_and_relations_are_read_from_the_phrase(bridge):
    plan = complete(bridge, {"place": "lake", "elements": [{"what": "birch"}, {"what": "reeds along the shore"}, {"what": "a forest at the far bank"}]})["plan"]
    assert plan["species"]["near"] == ["birch"]
    reeds = next(item for item in plan["elements"] if item["element"] == "reeds")
    assert (reeds["relation"], reeds["target"], reeds["args"]) == ("along", "shore", {"element": "reed"})


def test_the_catalog_lists_every_element_a_pack_declares_with_its_command(bridge):
    found = bridge.ok("compose_place", plan={"place": "lake"}, action="catalog")
    assert found["unregistered"] == []
    names = {entry["element"]: entry for entry in found["elements"]}
    for species in ("oak", "birch", "pine", "willow", "maple", "olive"):
        assert names[species]["command"] == "woodland" and names[species]["args"] == {"species": species}
    for element, command in (("lake", "liquid_body"), ("shore stones", "shore_stones"), ("engine", "engine"), ("tablecloth", "cloth_item"), ("room", "room")):
        assert names[element]["command"] == command
        assert set(names[element]["parameters"]) == set(COMMANDS[command].schema["properties"])
    declared = {(manifest["id"], element["command"]) for manifest in manifests() for element in manifest.get("elements", [])}
    assert declared == {(entry["pack"], entry["command"]) for entry in found["elements"]}


def test_a_pack_added_in_a_folder_appears_in_the_catalog(bridge):
    with tempfile.TemporaryDirectory() as folder:
        os.makedirs(os.path.join(folder, "lanterns"))
        with open(os.path.join(folder, "lanterns", "pack.toml"), "w", encoding="utf-8") as handle:
            handle.write('id = "lanterns"\nlayer = "domain"\ncore = ">=1,<2"\nrequires = []\ncommands = []\n\n'
                         '[[elements]]\nname = "lantern"\ncommand = "add_primitive"\nargs = { type = "cylinder" }\nstage = "props"\nplaces = ["hall"]\n\n'
                         '[[elements]]\nname = "lamp"\ncommand = "light_lamp"\nstage = "props"\nplaces = ["hall"]\n')
        found = catalog(COMMANDS, manifests(folder))
    assert [entry["element"] for entry in found["elements"]] == ["lantern"]
    assert found["elements"][0]["pack"] == "lanterns" and found["elements"][0]["args"] == {"type": "cylinder"}
    assert found["unregistered"] == [{"pack": "lanterns", "element": "lamp", "command": "light_lamp"}]


def test_ten_varied_plans_report_each_gap_with_its_nearest_alternative(bridge):
    for plan, expected in VARIED:
        result = complete(bridge, plan)
        reported = {(gap["kind"], gap["asked"], gap["nearest"]) for gap in result["gaps"]}
        assert reported >= set(expected), (plan, sorted(reported))
        assert len(result["gaps"]) >= len(expected)
        assert not [gap for gap in result["gaps"] if gap["kind"] == "season"], (plan, result["gaps"])
        built = {item.get("instead_of") for item in result["plan"]["elements"]}
        for kind, asked, nearest in expected:
            if kind == "element" and nearest != "no alternative":
                assert asked in built, (asked, result["plan"]["elements"])


def test_a_place_with_no_alternative_builds_nothing_and_says_so(bridge):
    result = bridge.ok("compose_place", plan={"place": "spaceship"})
    assert result["built"] is False and result["plan"]["place"] is None
    assert result["gaps"][0]["nearest"] == "no alternative"


def test_stages_run_in_dependency_order_and_a_cycle_is_refused(bridge):
    stages = [Stage("cover", ("cameras",), None, ""), Stage("cameras", ("ground",), None, ""), Stage("ground", (), None, "")]
    assert [stage.name for stage in ordered(stages)] == ["ground", "cameras", "cover"]
    plan = complete(bridge, {"place": "lake"})
    names = [stage["stage"] for stage in plan["stages"]]
    assert names.index("weather") < names.index("water") < names.index("view") < names.index("horizon") < names.index("cover") < names.index("wet")
    inside = [stage["stage"] for stage in complete(bridge, {"place": "woodland"})["stages"]]
    assert inside.index("trees") < inside.index("view")
    try:
        ordered([Stage("a", ("b",), None, ""), Stage("b", ("a",), None, "")])
    except Exception as error:
        assert "cycle" in str(error)
    else:
        raise AssertionError("a cycle of stages was accepted")


run(globals())
