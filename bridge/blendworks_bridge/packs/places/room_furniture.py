"""A room's furniture and the things on it: the table in the middle, chairs around it as people leave them, props and machines on their supports."""

import math

import numpy

from . import place_relations, room_rules

PROPS = "props"


def lived_in(site, index):
    generator = numpy.random.RandomState((site.plan["seed"] * 7919 + index * 104729) % (2 ** 31))
    return generator.uniform(-1.0, 1.0, 4)


def free_name(site, noun, used):
    base = noun.replace(" ", "_").replace("-", "_") or "prop"
    name, index = base, 1
    while name in used:
        index += 1
        name = f"{base}_{index}"
    used.add(name)
    return name


def table_spot(site, item):
    jitter = lived_in(site, 0) * site.age / room_rules.AGE
    centre = numpy.array(site.size) / 2.0 + jitter[:2] * room_rules.LIVED_IN["drift"]
    heading = item["turn"] if item["turn"] is not None else float(jitter[2] * room_rules.LIVED_IN["turn"])
    return float(centre[0]), float(centre[1]), heading


def place_table(site, item, name):
    x, y, heading = table_spot(site, item)
    extra = {key: value for key, value in room_rules.TABLE.items() if key not in ("family", "seed")}
    site.call("prop_family", family=item["args"]["family"], name=name, seed=room_rules.TABLE["seed"], location=[x, y, 0.0], **{**extra, **item["with"]})
    site.call("transform", name=name, rotation=[0.0, 0.0, heading])
    site.tables[name] = (x, y, heading, extra["dimensions"])
    site.placed.append({"object": name, "on": "floor", "support_top": 0.0})


def chair_spots(site, table, count):
    x, y, heading, size = site.tables[table]
    along = room_rules.CHAIR["along"] * size["length"]
    out = size["width"] / 2.0 + room_rules.CHAIR["clearance"]
    spots = [(-along, -out), (along, -out), (-along, out), (along, out)][:count]
    turn = math.radians(heading)
    pulled = int(abs(lived_in(site, 1)[0]) * count) % max(count, 1)
    found = []
    for index, (dx, dy) in enumerate(spots):
        jitter = lived_in(site, 10 + index) * site.age / room_rules.AGE
        dy += math.copysign(room_rules.LIVED_IN["pulled"] * site.age / room_rules.AGE, dy) if index == pulled else 0.0
        dx += jitter[0] * room_rules.LIVED_IN["drift"]
        cx, cy = x + dx * math.cos(turn) - dy * math.sin(turn), y + dx * math.sin(turn) + dy * math.cos(turn)
        facing = math.degrees(math.atan2(x - cx, -(y - cy))) + jitter[1] * room_rules.LIVED_IN["twist"]
        found.append((cx, cy, facing))
    return found


def place_around(site, item, target, used):
    count = item["count"] or room_rules.CHAIR["count"]
    names = []
    for cx, cy, facing in chair_spots(site, target, count):
        name = free_name(site, item["element"], used)
        site.call("prop_family", family=item["args"]["family"], name=name, seed=room_rules.CHAIR["seed"], location=[cx, cy, 0.0], **item["with"])
        site.call("transform", name=name, rotation=[0.0, 0.0, facing])
        site.placed.append({"object": name, "on": "floor", "support_top": 0.0})
        names.append(name)
    site.chairs.extend(names)


def slot(site, target, length):
    index = site.slots.get(target, 0)
    site.slots[target] = index + 1
    return room_rules.SUPPORT_SLOTS[index % len(room_rules.SUPPORT_SLOTS)] * length


def place_on(site, item, target, name):
    top = place_relations.top_of(target)
    x, y, heading, size = site.tables[target]
    if item["command"] == "cloth_item":
        site.call("cloth_item", name=name, **{item["args"]["item"]: {"table": target, "colliders": list(site.chairs)}, **item["with"]})
        return
    along, turn = slot(site, target, size["length"]), math.radians(heading)
    spot = [x + along * math.cos(turn), y + along * math.sin(turn), top]
    standing_on(site, item, name, spot, heading + (item["turn"] or 0.0), target, top)


def standing_on(site, item, name, spot, turn, support, top):
    args = {key: value for key, value in item["args"].items() if key != "item"}
    site.call(item["command"], name=name, location=spot, **args, **item["with"])
    site.call("transform", name=name, rotation=[0.0, 0.0, turn])
    place_relations.settle(site.call, name, top)
    site.placed.append({"object": name, "on": support, "support_top": top})
    if item.get("subject"):
        site.subject = name


def eye_spot(site):
    camera = room_rules.CAMERA
    width, depth = site.size
    eye = [camera["inset"], depth - camera["inset"], site.plan["camera"].get("eye_height", camera["eye"])]
    aim = [camera["aim"][0] * width, camera["aim"][1] * depth, camera["aim_height"]]
    return eye, aim


def sides_toward_eye(site, table):
    x, y, heading, size = site.tables[table]
    eye = numpy.array(eye_spot(site)[0][:2]) - numpy.array([x, y])
    turn = math.radians(heading)
    local = numpy.array([eye[0] * math.cos(turn) + eye[1] * math.sin(turn), -eye[0] * math.sin(turn) + eye[1] * math.cos(turn)])
    sides = [numpy.array(side, dtype=float) for side in room_rules.SIDES]
    return sorted(sides, key=lambda side: -float(side @ local))


def beside(site, table):
    x, y, heading, size = site.tables[table]
    index = site.slots.get("floor", 0)
    site.slots["floor"] = index + 1
    side = sides_toward_eye(site, table)[index % len(room_rules.SIDES)]
    reach = numpy.array([size["length"], size["width"]]) / 2.0 + room_rules.FLOOR_CLEARANCE
    dx, dy = side * reach
    turn = math.radians(heading)
    return [x + dx * math.cos(turn) - dy * math.sin(turn), y + dx * math.sin(turn) + dy * math.cos(turn), 0.0]


def place_on_floor(site, item, name):
    if site.tables:
        spot = beside(site, next(iter(site.tables)))
    else:
        index = site.slots.get("floor", 0)
        site.slots["floor"] = index + 1
        rule = room_rules.FLOOR_ROW
        spot = [site.size[0] - rule["from_wall"], rule["start"] + index * rule["spacing"], 0.0]
    standing_on(site, item, name, [float(value) for value in spot], item["turn"] or 0.0, "floor", 0.0)


def target_name(site, item, names):
    wanted = item["target"]
    return names.get(wanted) or names.get(wanted.split()[-1]) if wanted else None


def is_support(item, items):
    nouns = {other["target"] for other in items if other["target"]} | {other["target"].split()[-1] for other in items if other["target"]}
    return str(item["args"].get("family", "")) == room_rules.TABLE["family"] or item["noun"] in nouns


def furnish(site):
    used, names = set(), {}
    items = [item for item in site.plan["elements"] if item["stage"] == PROPS]
    first = [item for item in items if item["relation"] is None and is_support(item, items)]
    for item in first:
        site.call.working_on(item["what"])
        name = free_name(site, item["noun"], used)
        names[item["noun"]] = name
        place_table(site, item, name)
    for item in [item for item in items if item not in first]:
        site.call.working_on(item["what"])
        target = target_name(site, item, names) if item["relation"] in ("around", "on") else None
        name = free_name(site, item["noun"] if item["command"] != "cloth_item" else item["element"], used)
        if item["relation"] == "around" and target in site.tables:
            used.discard(name)
            place_around(site, item, target, used)
        elif target in site.tables:
            names[item["noun"]] = name
            place_on(site, item, target, name)
        else:
            names[item["noun"]] = name
            place_on_floor(site, item, name)
    return {"tables": list(site.tables), "chairs": list(site.chairs), "relations": place_relations.check(site.placed)}
