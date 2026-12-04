import json
import os
import re

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cad_materials.json")


def load():
    with open(DATA_FILE, encoding="utf-8") as handle:
        return json.load(handle)


DATA = load()
MATERIALS = tuple(DATA["materials"])
KINDS = tuple(DATA["kinds"])
OVERLAP_KINDS = frozenset(DATA["overlap_kinds"])
FLEXIBLE_WORDS = frozenset(DATA["flexible_words"])
FINISHES = ("organic",)
SOFT = frozenset(name for name, entry in DATA["materials"].items() if entry.get("soft"))


def density(material):
    return float(DATA["materials"][material]["density"])


def flexible(name):
    return any(token in FLEXIBLE_WORDS for token in re.split(r"[^a-z]+", name.lower()) if token)
