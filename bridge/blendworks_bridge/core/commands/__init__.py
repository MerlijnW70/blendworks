"""Imports the core command modules, then the command modules of every pack found through its pack.toml, and checks each pack registers exactly the commands its manifest lists."""

import importlib
import json
import os
import sys
import tomllib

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
        elif manifest["layer"] == "domain" and layers[other] != "foundation":
            problems.append(f"requires {other}, but a domain pack may require foundation packs only")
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


def alias_old_paths(loaded):
    with open(OLD_PATHS, encoding="utf-8") as handle:
        for old, new in json.load(handle).items():
            if new.split(".")[0] == "core" or new.split(".")[1] in loaded:
                sys.modules[f"{BRIDGE}.{old}"] = importlib.import_module(f"{BRIDGE}.{new}")


def load():
    for name in module_names(HERE):
        importlib.import_module(f"{__name__}.{name}")
    found = manifests()
    layers = {manifest["id"]: manifest["layer"] for manifest in found}
    for manifest in found:
        load_pack(manifest, layers)
    alias_old_paths(layers)
