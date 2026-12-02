import importlib
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.core import commands
from blendworks_bridge.core.registry import COMMANDS

BRIDGE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(commands.__file__))))
TWICE = 'from ....core.registry import command\n\n\n@command("erode", "Erodes again.")\ndef erode_again(ctx, args):\n    return {}\n'
COPIES = {"made": 0}


class Copy:
    def __init__(self):
        COPIES["made"] += 1
        self.name = f"blendworks_copy_{COPIES['made']}"
        self.parent = tempfile.mkdtemp(prefix="blendworks-packs-")
        self.root = os.path.join(self.parent, self.name)
        shutil.copytree(BRIDGE, self.root, ignore=shutil.ignore_patterns("__pycache__"))

    def manifest(self, pack):
        return os.path.join(self.root, "packs", pack, "pack.toml")

    def edit(self, pack, old, new):
        with open(self.manifest(pack), encoding="utf-8") as handle:
            text = handle.read()
        assert old in text, (pack, old)
        with open(self.manifest(pack), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace(old, new))

    def add(self, relative, text):
        with open(os.path.join(self.root, relative), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)

    def loader(self):
        sys.path.insert(0, self.parent)
        return importlib.import_module(f"{self.name}.core.commands")

    def load_error(self):
        try:
            self.loader().load()
        except ValueError as error:
            return str(error)
        finally:
            self.close()
        raise AssertionError("the copy loaded without an error")

    def close(self):
        sys.path.remove(self.parent)
        for name in [name for name in sys.modules if name == self.name or name.startswith(f"{self.name}.")]:
            del sys.modules[name]
        shutil.rmtree(self.parent, ignore_errors=True)


def test_every_pack_registers_exactly_the_commands_its_manifest_lists(bridge):
    listed = {}
    for manifest in commands.manifests():
        assert set(manifest) >= {"id", "version", "layer", "core", "requires", "commands"}, manifest["id"]
        assert commands.registered_by(f"blendworks_bridge.packs.{manifest['id']}") == set(manifest["commands"]), manifest["id"]
        for name in manifest["commands"]:
            assert name not in listed, f"{name} is listed by {listed.get(name)} and {manifest['id']}"
            listed[name] = manifest["id"]
    core = commands.registered_by("blendworks_bridge.core")
    assert core and not core & set(listed)
    assert core | set(listed) == set(COMMANDS)


def test_manifests_are_read_without_importing_their_packs(bridge):
    copy = Copy()
    try:
        loader = copy.loader()
        imported = {name for name in sys.modules if name.startswith(f"{copy.name}.packs")}
        found = loader.manifests()
        assert [manifest["layer"] for manifest in found] == sorted((manifest["layer"] for manifest in found), key=commands.LAYERS.index)
        assert {manifest["id"] for manifest in found} >= {"modelling", "materials", "render", "terrain", "trees", "cover", "forest", "rocks"}
        assert {name for name in sys.modules if name.startswith(f"{copy.name}.packs")} == imported
        assert not [name for name in imported if ".commands" in name]
    finally:
        copy.close()


def test_a_command_left_out_of_its_manifest_fails_at_load(bridge):
    copy = Copy()
    copy.edit("terrain", '  "erode",\n', "")
    assert copy.load_error() == "pack terrain: registers erode, which its pack.toml does not list"


def test_a_manifest_listing_a_command_its_pack_does_not_register_fails_at_load(bridge):
    copy = Copy()
    copy.edit("sky", "commands = [\n", 'commands = [\n  "erode",\n')
    assert copy.load_error() == "pack sky: lists erode in its pack.toml, but does not register it"


def test_a_command_registered_twice_fails_at_load(bridge):
    copy = Copy()
    copy.add(os.path.join("packs", "sky", "commands", "erode_again.py"), TWICE)
    copy.edit("sky", "commands = [\n", 'commands = [\n  "erode",\n')
    assert copy.load_error() == "command erode is registered twice"


def test_a_pack_needing_another_core_or_requiring_no_pack_fails_at_load(bridge):
    copy = Copy()
    copy.edit("render", 'core = ">=1,<2"', 'core = ">=2"')
    assert copy.load_error().startswith("pack render: needs core API >=2, the core is 1")
    copy = Copy()
    copy.edit("animation", "requires = []", 'requires = ["vegetation"]')
    assert copy.load_error().startswith("pack animation: requires vegetation, which is no pack")


def test_a_domain_pack_loads_with_the_domain_packs_it_declares(bridge):
    declared = {manifest["id"]: manifest["requires"] for manifest in commands.manifests()}
    assert "trees" in declared["forest"] and "terrain" in declared["cover"] and {"sky", "terrain"} <= set(declared["liquids"]) and "rocks" in declared["terrain"]
    copy = Copy()
    try:
        copy.edit("animation", "requires = []", 'requires = ["sky"]')
        copy.loader().load()
    finally:
        copy.close()


def test_every_pack_command_describes_the_pack_that_registers_it(bridge):
    described = {entry["name"]: entry for entry in bridge.ok("describe")["commands"]}
    for manifest in commands.manifests():
        for name in manifest["commands"]:
            assert described[name]["pack"] == manifest["id"], name
    assert {described[name]["pack"] for name in ("grow_tree", "ground_cover", "woodland", "fracture", "shore_stones")} == {"trees", "cover", "forest", "rocks", "terrain"}
    assert not [name for name in commands.registered_by("blendworks_bridge.core") if "pack" in described.get(name, {})]


def test_core_api_ranges_accept_only_the_versions_they_name(bridge):
    assert commands.accepts(">=1,<2") and commands.accepts("1") and commands.accepts("<=1")
    assert not commands.accepts(">=2") and not commands.accepts("<1") and not commands.accepts("==2")


run(globals())
