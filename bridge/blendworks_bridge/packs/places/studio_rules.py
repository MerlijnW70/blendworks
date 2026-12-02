"""Rules of a composed studio: the paper cyclorama, the product lighting of studio practice and the hero camera."""

PRACTICE = {
    "source": "F. Hunter, S. Biver, P. Fuqua, Light: Science and Magic, 5th ed., Focal Press 2015, ch. 5-7 (metal, glossy edges, backgrounds)",
    "key": {"azimuth": -55.0, "elevation": 52.0, "distance": 2.4, "size": 4.0, "energy": 90.0, "color": [1.0, 0.97, 0.93],
            "basis": "large soft key high at the front side, wide as a scrim so flat metal shows a falloff"},
    "strips": {"azimuth": 95.0, "elevation": 8.0, "distance": 1.4, "width": 0.2, "height": 1.1, "energy": 22.0, "color": [1.0, 0.98, 0.95],
               "basis": "tall strips beside and behind draw edge highlights"},
    "rim": {"azimuth": 165.0, "elevation": 38.0, "distance": 2.0, "size": 0.6, "energy": 160.0, "color": [0.92, 0.95, 1.0],
            "basis": "back light separates the subject from the background"},
    "background": {"distance": 1.4, "size": 1.0, "lift": 0.3, "energy": 12.0, "color": [0.95, 0.96, 1.0],
                   "basis": "a light on the backdrop behind the subject; its falloff darkens the edges"},
    "world": {"color": [0.005, 0.005, 0.006], "strength": 1.0},
    "fill_share": 0.62,
    "third_reach": 0.85,
    "lens": 85.0,
    "sensor": 36.0,
    "aspect": 16.0 / 9.0,
    "camera": {"fstop": 5.6, "exposure": 0.0, "view_transform": "AgX", "look": "base_contrast", "facing": -1.0},
}
PAPER = {"color": [0.035, 0.036, 0.04], "roughness": 0.95}
CURVE_STEPS = 18
EYE_PART = {"engine": "crankshaft"}
FOCUS_PART = {"engine": "block"}
SUBJECT_TURN = 35.0
