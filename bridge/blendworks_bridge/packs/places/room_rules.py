"""Rules of a composed room: the house around it, its window, door and finishes, how furniture stands, and where the photographer stands."""

HALL_WIDTH = 2.4
LAYOUT = {
    "window": {"from_corner": 2.4, "width": 1.6, "height": 1.45, "sill": 0.8, "bars": [1, 1], "open": 9.0, "open_sash": 1},
    "door": {"from_front": 3.3, "open": 48.0, "hinge": "right", "swing": "in", "panels": 2},
    "hall_window": {"from_corner": 1.2, "width": 0.9, "seed": 3},
}
ROOM_NAMES = {"dining_room": "Dining", "living_room": "Living", "kitchen": "Kitchen", "bedroom": "Bedroom", "workshop": "Workshop", "hall": "Hall"}
FINISHES = {
    "planks": {"pattern": "planks", "angle": 90.0, "seed": 2},
    "tiles": {"pattern": "tiles", "size": 0.25, "offset": 0.0, "seed": 5},
    "paint": {"kind": "paint", "color": [0.72, 0.68, 0.6], "seed": 4},
    "render": {"kind": "plaster", "color": [0.5, 0.5, 0.47], "seed": 4},
    "wallpaper": {"kind": "wallpaper", "color": [0.6, 0.6, 0.52], "ink": [0.32, 0.4, 0.33], "pattern": "stripes", "repeat": 0.18, "seed": 6},
}
HALL = {"floor": {"pattern": "tiles", "material": "terracotta"}, "walls": "wallpaper", "trim": {"cornice": 0.0, "seed": 2}}
TRIM_SEED = 1
SUBJECT_VIEW = {"eye_height": [1.4, 1.7], "lens": [24.0, 50.0], "distance": [1.2, 4.0]}
AGE = 0.35
CAMERA = {"inset": 0.45, "eye": 1.45, "aim": [0.7115, 0.2273], "aim_height": 0.95, "lens": 18.0, "fstop": 5.6, "focus": 3.0}
SURROUNDINGS = {"budget": 400_000, "seed": 3}
TABLE = {"family": "furniture/table", "dimensions": {"length": 1.6, "width": 0.9}, "styles": {"top": "planks", "leg": "square_tapered"}, "seed": 2}
CHAIR = {"family": "furniture/chair", "seed": 5, "clearance": 0.25, "along": 0.26, "count": 4}
LIVED_IN = {"turn": 6.0, "twist": 18.0, "pulled": 0.3, "drift": 0.06}
SUPPORT_SLOTS = [0.0, 0.32, -0.32, 0.42, -0.42]
FLOOR_ROW = {"start": 0.6, "spacing": 0.8, "from_wall": 0.45}
SIDES = [[0.0, -1.0], [1.0, 0.0], [-1.0, 0.0], [0.0, 1.0]]
FLOOR_CLEARANCE = 0.35
