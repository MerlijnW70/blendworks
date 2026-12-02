"""The catalog of what the packs can build, generated from each pack's manifest elements and the command registry."""

from ...core.commands import manifests


def schema_at(schema, path):
    found = schema
    for part in path.split("."):
        while found.get("type") == "array":
            found = found.get("items", {})
        found = found.get("properties", {}).get(part)
        if found is None:
            return None
    while found.get("type") == "array":
        found = found.get("items", {})
    return found


def choices(command, path):
    found = schema_at(command.schema, path)
    return list(found.get("enum", [])) if found else []


def entry(pack, declared, command, name, args):
    return {
        "element": name,
        "pack": pack,
        "command": declared["command"],
        "stage": declared["stage"],
        "args": args,
        "parameters": sorted(command.schema.get("properties", {})),
        "places": list(declared.get("places", [])),
        "aliases": list(declared.get("aliases", [])),
        "nearest_for": list(declared.get("nearest_for", [])),
        "targets": list(declared.get("targets", [])),
        "grown_by": dict(declared.get("grown_by", {})),
    }


def expanded(pack, declared, command):
    if "choices" not in declared:
        return [entry(pack, declared, command, declared["name"], dict(declared.get("args", {})))]
    path = declared["choices"]
    key = path.split(".")[-1]
    made = []
    for value in choices(command, path):
        name = str(value).split("/")[-1].replace("_", " ")
        made.append(entry(pack, dict(declared, aliases=[]), command, name, {**declared.get("args", {}), key: value}))
    return made


def catalog(commands, found=None):
    elements, missing, named, chosen = [], [], [], []
    for manifest in manifests() if found is None else found:
        for declared in manifest.get("elements", []):
            command = commands.get(declared["command"])
            if command is None:
                missing.append({"pack": manifest["id"], "element": declared["name"], "command": declared["command"]})
                continue
            made = expanded(manifest["id"], declared, command)
            (chosen if "choices" in declared else named).extend(made)
            elements.extend(made)
    named_calls = {call_of(item) for item in named}
    shadowed = [item for item in chosen if call_of(item) in named_calls]
    return {"elements": [item for item in elements if not any(item is other for other in shadowed)], "unregistered": missing}


def call_of(item):
    return item["command"], repr(sorted(item["args"].items()))


def fits(element, place, kind):
    return place in element["places"] or kind in element["places"]
