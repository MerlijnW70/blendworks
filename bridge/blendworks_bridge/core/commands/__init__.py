"""Imports the core command modules, then the command modules of every pack found through its pack.toml, and checks each pack registers exactly the commands its manifest lists."""

import importlib
import json
import os
import sys
import tomllib
from importlib.machinery import ModuleSpec, PathFinder
from ..registry import COMMANDS

CORE_API = 1
LAYERS = ("foundation", "domain")
HERE = os.path.dirname(os.path.abspath(__file__))
PACKS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "packs")
OLD_PATHS = os.path.join(os.path.dirname(HERE), "old_paths.json")
BRIDGE = __name__.rsplit(".", 2)[0]
BOUNDS = {">=": int.__ge__, "<=": int.__le__, ">": int.__gt__, "<": int.__lt__, "==": int.__eq__}

def module_names(folder):
    stems = sorted(name[:-3] for name in os.listdir(folder) if name.endswith(".py")) if os.path.isdir(folder) else []
    return [stem for stem in stems if stem != "__init__"]
def read_manifest(folder):
    with open(os.path.join(folder, "pack.toml"), "rb") as handle:
        return tomllib.load(handle)
def manifests(packs=PACKS):
    folders = sorted(os.listdir(packs)) if os.path.isdir(packs) else []
    found = [read_manifest(os.path.join(packs, name)) for name in folders if os.path.isfile(os.path.join(packs, name, "pack.toml"))]
    return sorted(found, key=lambda manifest: (LAYERS.index(manifest["layer"]), manifest["id"]))
def accepts(versions, version=CORE_API):
    for bound in (part.strip() for part in str(versions).split(",")):
        operator = next((key for key in BOUNDS if bound.startswith(key)), "==")
        if not BOUNDS[operator](version, int(bound.removeprefix(operator))):
            return False
    return True
def manifest_problems(manifest, layers):
    problems = [] if accepts(manifest["core"]) else [f"needs core API {manifest['core']}, the core is {CORE_API}"]
    for other in manifest["requires"]:
        if other not in layers:
            problems.append(f"requires {other}, which is no pack")
    return problems
def registered_by(package):
    return {name for name, command in COMMANDS.items() if command.run.__module__.startswith(f"{package}.")}

def load_pack(manifest, layers):
    package = f"{BRIDGE}.packs.{manifest['id']}"
    problems = manifest_problems(manifest, layers)
    for name in manifest.get("limits", []) + manifest.get("hooks", []):
        importlib.import_module(f"{package}.{name}")
    for name in module_names(os.path.join(PACKS, manifest["id"], "commands")):
        importlib.import_module(f"{package}.commands.{name}")
    registered, listed = registered_by(package), set(manifest["commands"])
    problems += [f"registers {name}, which its pack.toml does not list" for name in sorted(registered - listed)]
    problems += [f"lists {name} in its pack.toml, but does not register it" for name in sorted(listed - registered)]
    if problems:
        raise ValueError(f"pack {manifest['id']}: " + "; ".join(problems))

class _AliasFinder:
    def __init__(self, aliases):
        self.aliases = aliases
        self.parents = {".".join(name.split(".")[:i]) for name in aliases for i in range(1, name.count(".") + 1)}
    def find_spec(self, fullname, path, target=None):
        if fullname in self.aliases:
            return ModuleSpec(fullname, self)
        if fullname in self.parents and PathFinder.find_spec(fullname, path, target) is None:
            return ModuleSpec(fullname, self, is_package=True)
        return None
    def create_module(self, spec):
        if spec.name not in self.aliases:
            return None
        module = importlib.import_module(self.aliases[spec.name])
        spec.loader_state = module.__spec__
        return module
    def exec_module(self, module):
        if module.__spec__.loader_state is not None:
            module.__spec__ = module.__spec__.loader_state

def alias_old_paths(loaded):
    with open(OLD_PATHS, encoding="utf-8") as handle:
        aliases = {f"{BRIDGE}.{old}": f"{BRIDGE}.{new}" for old, new in json.load(handle).items() if new.split(".")[0] == "core" or new.split(".")[1] in loaded}
    sys.meta_path[:] = [_AliasFinder(aliases), *(finder for finder in sys.meta_path if not isinstance(finder, _AliasFinder))]

def load():
    for name in module_names(HERE):
        importlib.import_module(f"{__name__}.{name}")
    found = manifests()
    layers = {manifest["id"]: manifest["layer"] for manifest in found}
    for manifest in found:
        load_pack(manifest, layers)
    alias_old_paths(layers)
