import json
import os
import re

SOURCES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "label_sources.json")
NUMBERED = re.compile(r"^(?:[a-z]?\d+|\d+[a-z]?)$")
LONGEST_TEXT = 4096
DEPTH = 4


def sources():
    with open(SOURCES_FILE, encoding="utf-8") as handle:
        return json.load(handle)


SOURCES = sources()


def plain(value, depth=0):
    if hasattr(value, "to_dict"):
        value = value.to_dict()
    if isinstance(value, str) and value[:1] in "{[" and len(value) < LONGEST_TEXT * 64:
        try:
            value = json.loads(value)
        except ValueError:
            return value
    if isinstance(value, dict) and depth < DEPTH:
        return {str(key): plain(item, depth + 1) for key, item in value.items()}
    return value


def flattened(prefix, value, into):
    if isinstance(value, dict):
        for key, item in value.items():
            flattened(f"{prefix}.{key}" if prefix else key, item, into)
        return into
    into[prefix] = value
    return into


def bag_of(*blocks):
    bag = {}
    for block in blocks:
        if block is None or not hasattr(block, "keys"):
            continue
        for key in block.keys():
            try:
                value = plain(block[key])
            except (TypeError, ValueError):
                continue
            bag[key] = True if isinstance(value, dict) else value
            flattened(key, value, bag)
    return bag


def leaf(key):
    return key.rsplit(".", 1)[-1]


def scalar(value):
    return isinstance(value, (str, int, float)) and not isinstance(value, bool) and str(value) != ""


def fields_of(bag):
    found = {}
    for field, names in SOURCES["fields"].items():
        for name in names:
            hits = sorted(key for key, value in bag.items() if leaf(key) == name and scalar(value))
            if hits:
                found[field] = str(bag[min(hits, key=lambda key: (key.count("."), key))])
                break
    return found


def attribute_names(obj):
    data = getattr(obj, "data", None)
    attributes = getattr(data, "attributes", None)
    return set(attributes.keys()) if attributes is not None else set()


def matches(rule, bag, attributes, materials):
    if "key" in rule:
        return any(key == rule["key"] or leaf(key) == rule["key"] for key in bag)
    if "attribute" in rule:
        return rule["attribute"] in attributes
    return any(name and name.startswith(rule["material"]) for name in materials)


def kind_rule(bag, attributes, materials):
    return next((rule for rule in SOURCES["kinds"] if matches(rule, bag, attributes, materials)), None)


def without_prefix(name, prefixes):
    for prefix in sorted((prefix for prefix in prefixes if prefix), key=len, reverse=True):
        if name.startswith(prefix + "_") and len(name) > len(prefix) + 1:
            return name[len(prefix) + 1:]
    return name


def word(token):
    return token.rstrip("0123456789") if any(letter.isalpha() for letter in token) and not NUMBERED.match(token) else token


def stem(name, prefixes=()):
    text = without_prefix(name, prefixes)
    tokens = [token for token in re.split(r"[_.\s]+", text.lower()) if token]
    kept = [word(token) for token in tokens if not NUMBERED.match(token) and token not in SOURCES["skip_tokens"]]
    kept = [token for token in kept if token]
    return "_".join(kept) or (tokens[0] if tokens else name.lower())


def describe(obj, materials, extra=()):
    bag = bag_of(obj, getattr(obj, "data", None), *extra)
    labels = fields_of(bag)
    rule = kind_rule(bag, attribute_names(obj), materials)
    if rule is not None:
        labels["kind"] = rule["kind"]
        for field in rule.get("without", ()):
            labels.pop(field, None)
    return labels
