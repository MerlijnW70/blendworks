"""Builds an interior place: the house shell with its window and door, the furniture, the world outside, the finishes worn by use, and the daylight."""

from . import place_relations, place_rules, place_sky, room_furniture, room_rules
from .place_stages import Stage, run

WALLS = "House_walls"


class Room:
    def __init__(self, calls, plan):
        self.call = calls
        self.plan = plan
        self.place = plan["place"]
        self.rule = place_rules.ROOM_RULES[self.place]
        self.quality = place_rules.QUALITY_RULES[plan["quality"]]
        self.name = room_rules.ROOM_NAMES[self.place]
        self.size = list(self.rule["size"])
        self.age = self.rule.get("age", room_rules.AGE)
        self.shots = []
        self.tables = {}
        self.chairs = []
        self.placed = []
        self.slots = {}
        self.subject = None

    def has_hall(self):
        return self.rule["hall"]

    def names(self):
        return [self.name, "Hall"] if self.has_hall() else [self.name]


def world(site):
    site.call.working_on("world")
    site.call("new_scene")


def rooms(site):
    width, depth = site.size
    found = [{"name": site.name, "plan": [[0.0, 0.0], [width, 0.0], [width, depth], [0.0, depth]]}]
    if site.has_hall():
        far = width + room_rules.HALL_WIDTH
        found.append({"name": "Hall", "plan": [[width, 0.0], [far, 0.0], [far, depth], [width, depth]]})
    return found


def openings(site):
    layout = room_rules.LAYOUT
    window = layout["window"]
    found = [{"name": "window", "kind": "window", "at": [window["from_corner"], 0.0], "width": window["width"], "height": window["height"], "sill": window["sill"]}]
    if site.has_hall():
        found.append({"name": "hall_door", "kind": "door", "at": [site.size[0], layout["door"]["from_front"]], "room": site.name})
        found.append({"name": "hall_window", "kind": "window", "at": [site.size[0] + layout["hall_window"]["from_corner"], 0.0], "width": layout["hall_window"]["width"]})
    return found


def shell(site):
    site.call.working_on("room")
    layout = room_rules.LAYOUT
    site.call("room", age=site.age, rooms=rooms(site), openings=openings(site))
    window = layout["window"]
    site.call("window", walls=WALLS, opening="window", bars=window["bars"], open=window["open"], open_sash=window["open_sash"])
    if site.has_hall():
        site.call("window", walls=WALLS, opening="hall_window", seed=layout["hall_window"]["seed"])
        door = layout["door"]
        site.call("door", walls=WALLS, opening="hall_door", open=door["open"], hinge=door["hinge"], swing=door["swing"], panels=door["panels"])


def furniture(site):
    return room_furniture.furnish(site)


def outside(site):
    site.call.working_on("camera")
    if site.subject is not None:
        frame_subject(site)
    else:
        eye, aim = room_furniture.eye_spot(site)
        site.call("add_camera", name="eye", location=eye, target=aim, lens=room_rules.CAMERA["lens"])
    site.shots.append({"view": "room", "camera": "eye"})
    site.call.working_on("view outside")
    budget = max(1000, int(room_rules.SURROUNDINGS["budget"] * site.quality["cover_share"]))
    weather = {"weather": site.plan["weather"]} if site.plan["weather"] != "fair_cumulus" else {}
    site.call("surroundings", walls=WALLS, sun=place_sky.sun_angles(site.plan), detail=site.quality["room_detail"], budget=budget,
              seed=room_rules.SURROUNDINGS["seed"] + site.plan["seed"] - place_rules.DEFAULT_SEED, **weather)


def frame_subject(site):
    view = room_rules.SUBJECT_VIEW
    parts = [obj.name for obj in place_relations.parts_of(site.subject)]
    site.call("compose_camera", name="eye", subject=parts, ground=[f"{site.name}_floor"], eye_height=list(view["eye_height"]), lens=list(view["lens"]),
              distance=list(view["distance"]))


def finishes(site):
    site.call.working_on("finishes")
    own = {"floor": site.rule["floor"], "walls": site.rule["walls"]}
    floors = {site.name: own["floor"], "Hall": room_rules.HALL["floor"]}
    walls = {site.name: own["walls"], "Hall": room_rules.HALL["walls"]}
    tables = {"furniture": list(site.tables)} if site.tables else {}
    chairs = {"furniture": list(site.chairs)} if site.chairs else {}
    for name in site.names():
        floor = floors[name]
        extra = {key: value for key, value in floor.items() if key not in ("pattern", "material")}
        site.call("floor_finish", walls=WALLS, room=name, material=floor["material"], **{**room_rules.FINISHES[floor["pattern"]], **extra},
                  **(tables if name == site.name else {}))
    for name in site.names():
        site.call("wall_finish", walls=WALLS, room=name, **room_rules.FINISHES[walls[name]], **(chairs if name == site.name else {}))
    for name in site.names():
        trim = {"seed": room_rules.TRIM_SEED, **chairs, **site.rule.get("trim", {})} if name == site.name else room_rules.HALL["trim"]
        site.call("trim", walls=WALLS, room=name, **trim)


def light(site):
    site.call.working_on("daylight")
    camera = room_rules.CAMERA
    site.call("daylight", walls=WALLS, exposure_room=site.name, camera="eye")
    site.call("camera_setup", name="eye", fstop=camera["fstop"], focus_distance=camera["focus"])


STAGES = (
    Stage("world", (), world, "an empty scene in metres"),
    Stage("shell", ("world",), shell, "the house: walls, the window and the door to the hall"),
    Stage("furniture", ("shell",), furniture, "furniture stands on the floor; what is on it stands on its top"),
    Stage("outside", ("furniture",), outside, "the garden and the street seen through the window, under the plan's sun"),
    Stage("finishes", ("furniture", "outside"), finishes, "floors and walls wear where the furniture stands and is used"),
    Stage("light", ("finishes",), light, "daylight through the window sets the exposure for the camera"),
)


def stages(plan):
    return STAGES


def build(calls, plan):
    site = Room(calls, plan)
    return site, run(STAGES, site)
