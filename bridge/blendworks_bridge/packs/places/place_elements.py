"""Element phrases of a plan matched to the catalog: what each names, where it stands, and the gaps with their nearest alternative."""

import difflib
import re

from .place_catalog import fits

ARTICLES = ("a", "an", "the", "some", "few", "several", "many", "two", "three", "four", "five", "six", "pair", "of", "old", "small", "large", "big",
            "tall", "little", "single")
RELATIONS = ("flowing into", "along", "around", "under", "beside", "on", "in", "at", "by", "near", "through", "across", "over", "with")
WITH = "with"
COUNT_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "pair": 2, "several": 4, "few": 3, "many": 8}
CUTOFF = 0.75
NO_ALTERNATIVE = "no alternative"
DEFINITE = "the"


def words(text):
    return [word for word in re.split(r"[^a-z0-9/\-]+", text.lower()) if word]


def split_relation(phrase):
    tokens = words(phrase)
    for index, token in enumerate(tokens):
        for relation in RELATIONS:
            parts = relation.split()
            if index > 0 and tokens[index:index + len(parts)] == parts:
                return " ".join(tokens[:index]), relation, " ".join(tokens[index + len(parts):])
    return " ".join(tokens), None, None


def noun(text):
    tokens = words(text)
    while tokens and tokens[0] in ARTICLES:
        tokens = tokens[1:]
    return " ".join(tokens)


def counted(text):
    first = words(text)[:2]
    return next((COUNT_WORDS[word] for word in first if word in COUNT_WORDS), None)


def singular(text):
    return text[:-1] if text.endswith("s") and not text.endswith("ss") else text


def names_of(element):
    return [element["element"], *element["aliases"]]


def candidates(wanted, elements):
    exact = [element for element in elements for candidate in (wanted, singular(wanted))
             if candidate in names_of(element) or candidate in [singular(name) for name in names_of(element)]]
    if exact:
        return exact
    found = []
    for element in elements:
        longest = max((len(name) for name in names_of(element) if re.search(rf"(^|\s){re.escape(name)}s?(\s|$)", wanted)), default=0)
        if longest:
            found.append((longest, element))
    best = max((length for length, _ in found), default=0)
    return [element for length, element in found if length == best]


def match(text, elements, target=None):
    wanted = noun(text)
    if not wanted:
        return None
    found = candidates(wanted, elements)
    placed = [element for element in found if target and any(word in words(target) for word in element["targets"])]
    return (placed or [element for element in found if not element["targets"]] or found or [None])[0]


def nearest(text, elements, place, kind):
    wanted = noun(text)
    fitting = [element for element in elements if fits(element, place, kind)]
    for element in fitting:
        if any(re.search(rf"(^|\s){re.escape(word)}s?(\s|$)", wanted) for word in element["nearest_for"]):
            return element["element"]
    names = {name: element["element"] for element in fitting for name in names_of(element)}
    close = difflib.get_close_matches(wanted, list(names), 1, CUTOFF) or difflib.get_close_matches(singular(wanted), list(names), 1, CUTOFF)
    return names[close[0]] if close else None


def same_command(element, elements, place, kind):
    for other in elements:
        if other["command"] == element["command"] and fits(other, place, kind) and other["stage"] == element["stage"]:
            return other["element"]
    return None


def by_name(name, elements, place, kind):
    return next((element for element in elements if element["element"] == name and fits(element, place, kind)), None) if name else None


def beside_or_on(element):
    standing = element is not None and str(element["args"].get("family", "")).startswith("furniture/")
    return "around" if standing else "on"


def resolve(entry, elements, place, kind):
    what = entry["what"]
    head, relation, target = split_relation(what)
    if "where" in entry:
        _, relation, target = split_relation(f"it {entry['where']}")
    parts = [(head, relation, target)]
    if relation == WITH and target:
        pieces = [piece for piece in re.split(r"\band\b|,", target) if noun(piece)]
        parts = [(head, None, None)] + [(piece, beside_or_on(match(piece, elements)), head) for piece in pieces]
    found, gaps = [], []
    for text, where, of in parts:
        element = match(text, elements, of)
        item = {"what": what if len(parts) == 1 else text.strip(), "noun": noun(text), "relation": where, "target": noun(of) if of else None,
                "count": entry.get("count") or counted(text), "with": entry.get("with", {}) if text == head else {}, "turn": entry.get("turn"),
                "subject": text == head and words(text)[:1] == [DEFINITE]}
        gap = None
        if element is None:
            gap = {"kind": "element", "asked": item["what"], "reason": "no pack builds it", "nearest": nearest(text, elements, place, kind)}
        elif not fits(element, place, kind):
            gap = {"kind": "element", "asked": item["what"], "reason": f"{element['pack']} builds {element['element']}, but a {place} does not compose it",
                   "nearest": same_command(element, elements, place, kind) or nearest(text, elements, place, kind)}
        if gap is not None:
            gap["nearest"] = gap["nearest"] or NO_ALTERNATIVE
            gaps.append(gap)
            element = by_name(gap["nearest"], elements, place, kind)
            item["instead_of"] = item["what"]
        if element is not None:
            found.append(dict(item, element=element["element"], command=element["command"], stage=element["stage"], args=dict(element["args"]),
                              pack=element["pack"], grown_by=dict(element["grown_by"])))
    return found, gaps
