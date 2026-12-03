import json

from .prop_checks import Solid, pair_fit
from .wood_check_contact import OPEN_REACH, TOUCH, contact
from .wood_check_surface import Surface, boxes_meet

WOOD = "wood"
TEXTILE = "textile"
HARDWARE = "hardware"
SKIN = "skin"
DEEP = OPEN_REACH * 0.9
FLEXIBLE = 0.003
FLEXIBLE_SOURCE = "splint and veneer under 3 mm thick bend round a rung by hand and lie on it under tension, so they are woven strands, not rigid parts (Alexander, Make a Chair from a Tree, 1978)"


def part_kind(obj):
    text = obj.get("wood_frame")
    if not text:
        return HARDWARE
    frame = json.loads(text)
    if frame.get("bark_of"):
        return SKIN
    if frame.get("textile") or frame.get("section", {}).get("thickness", 1.0) <= FLEXIBLE:
        return TEXTILE
    if frame.get("hardware"):
        return HARDWARE
    return WOOD


def skin_owner(obj):
    text = obj.get("wood_frame")
    return json.loads(text).get("bark_of") if text else None


def closest_and_deepest(a, b):
    solids = [Solid(a), Solid(b)]
    try:
        return pair_fit(*solids)
    finally:
        for solid in solids:
            solid.free()


class Survey:
    def __init__(self, parts):
        self.objects = {part.name: part for part in parts}
        self.kinds = {part.name: part_kind(part) for part in parts}
        self.surfaces = {name: Surface(obj) for name, obj in self.objects.items() if self.kinds[name] != SKIN}
        self.skins = {name: skin_owner(obj) for name, obj in self.objects.items() if self.kinds[name] == SKIN}
        self.pairs = {}
        names = sorted(self.surfaces)
        everything = list(self.surfaces.values())
        for index, a in enumerate(names):
            for b in names[index + 1:]:
                if self.kinds[a] == TEXTILE and self.kinds[b] == TEXTILE:
                    continue
                if not boxes_meet(self.surfaces[a], self.surfaces[b], OPEN_REACH):
                    continue
                found = contact(self.surfaces[a], self.surfaces[b], everything)
                if found["penetration"] >= DEEP:
                    found["penetration"] = max(found["penetration"], closest_and_deepest(self.objects[a], self.objects[b])[1])
                if found["touching"] or found["penetration"] > 0.0 or found["nearest"] <= OPEN_REACH:
                    self.pairs[(a, b)] = found

    def between(self, a, b):
        return self.pairs.get((a, b)) or self.pairs.get((b, a))

    def engaged(self, a, b):
        found = self.between(a, b)
        return found is not None and (found["touching"] or found["penetration"] > TOUCH)

    def joint_fit(self, host, member):
        found = self.between(host, member)
        closest, deepest = closest_and_deepest(self.objects[host], self.objects[member])
        if found is not None and found["touching"]:
            gap = found["gap"] or 0.0
        else:
            gap = closest
        penetration = max(deepest, found["penetration"] if found is not None else 0.0)
        return {"gap": None if gap is None else round(gap, 6), "penetration": round(penetration, 6)}
