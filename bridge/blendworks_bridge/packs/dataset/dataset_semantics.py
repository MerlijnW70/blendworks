import json
import os
import re


SOURCES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "semantic_classes.json")
PACKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPE_NAME = r"^[a-z0-9_]+$"


def sources():
    with open(SOURCES_FILE, encoding="utf-8") as handle:
        return json.load(handle)


SOURCES = sources()


def phrase(text):
    cut = text
    for end in SOURCES["phrase_ends"]:
        cut = cut.split(end)[0]
    words = [word for word in cut.lower().replace(",", " ").split() if word not in SOURCES["phrase_drops"]]
    return "_".join(words)


def recipe_file(folder, name, seen=()):
    if not re.match(RECIPE_NAME, str(name)) or name in seen:
        return None
    path = os.path.join(PACKS, *folder, f"{name}.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        recipe = json.load(handle)
    parent = recipe_file(folder, recipe["extends"], seen + (name,)) if recipe.get("extends") else None
    if parent is not None:
        recipe = dict(parent, **recipe, params=dict(parent.get("params", {}), **recipe.get("params", {})))
    return recipe


def recipe_of(head):
    for record, place in SOURCES["recipe_records"].items():
        text = head.get(record) if head is not None else None
        if not text:
            continue
        try:
            return recipe_file(place["folder"], json.loads(text)[place["name"]])
        except (KeyError, ValueError):
            return None
    return None


def recipe_roles(recipe):
    roles = {}
    for entry in (recipe or {}).get("params", {}).values():
        described = phrase(entry.get("source", ""))
        for part in entry.get("parts", ()):
            if described:
                roles[part] = described
    return roles


def exact(raw):
    return SOURCES["parts"].get(raw)


def partial(raw):
    tokens = raw.split("_")
    for size in range(len(tokens) - 1, 0, -1):
        for start in range(len(tokens) - size, -1, -1):
            found = SOURCES["parts"].get("_".join(tokens[start:start + size]))
            if found is not None:
                return found
    return None


class Semantics:
    def __init__(self):
        self.recipes = {}
        self.gaps = {}

    def roles(self, head_name, head):
        if head_name not in self.recipes:
            recipe = recipe_of(head)
            self.recipes[head_name] = (recipe_roles(recipe), (recipe or {}).get("title", ""))
        return self.recipes[head_name]

    def part(self, raw, name, head_name, head, alternatives=()):
        roles, _title = self.roles(head_name, head)
        suffix = name[len(head_name) + 1:] if name.startswith(head_name + "_") else None
        if suffix in roles:
            return roles[suffix], "recipe"
        candidates = [candidate for candidate in (raw, *alternatives) if candidate]
        for lookup in (exact, partial):
            for candidate in candidates:
                found = lookup(candidate)
                if found is not None:
                    return found, "vocabulary"
        self.gaps.setdefault("parts", set()).add(raw)
        return raw, None

    def coarse(self, fine, labels, head_name, head):
        _roles, title = self.roles(head_name, head)
        words = SOURCES["coarse_words"]
        for word in re.findall(r"[a-z]+", title.lower()):
            if word in words:
                return words[word]
        for candidate in (fine, labels.get("kind"), labels.get("role")):
            if candidate in words:
                return words[candidate]
        self.gaps.setdefault("objects", set()).add(fine)
        return None

    def report(self):
        return {level: sorted(names) for level, names in sorted(self.gaps.items())}
