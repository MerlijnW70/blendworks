BARTON = "Barton, Chip Carving: Techniques and Patterns (Sterling, 1984)"
MOOR = "Moor, The Complete Book of Chip Carving (Sterling, 1988)"

KNIFE = {
    "angle": 65.0,
    "hand": 1.5,
    "source": f"the chip knife is stabbed in along each line of the chip at a steady 65 degrees to the face, so the three walls meet at one point under the chip's middle; "
              f"a looser 60 degrees cuts wider, shallower chips ({BARTON}; {MOOR})",
}

BORDER = {
    "width": 0.01,
    "pitch": 0.01,
    "source": f"border chips are laid out on a grid as wide as the band, about 6-15 mm, each repeat one grid square: teeth as a row of triangles with alternating apexes, "
              f"diamonds as two chips meeting at a ridge, stars as four chips around a point, "
              f"and where the motifs touch, the half chips between them fill the band to its edges ({BARTON}; {MOOR})",
}

ROSETTE = {
    "points": 16,
    "inner": {"star": 0.3, "compass": 0.6, "swirl": 0.25},
    "valley": 0.62,
    "nest": 0.85,
    "source": f"rosettes are divided with dividers into equal points round a circle; a star's points reach the scribed circle and its valleys about half way in, "
              f"the ground between the points is chipped out to the circle, a compass ring "
              f"runs between two circles, and nested rings repeat the figure inside ({BARTON}; {MOOR})",
}

SWIRL = {
    "sweep": 80.0,
    "bulge": -0.22,
    "widest": 0.2,
    "ridge": 0.12,
    "source": f"a swirl rosette's chips are laid out with compass arcs from the inner circle to the rim, every arc turning the same way, and each chip is cut with two "
              f"curved walls meeting along its middle, leaving a thin ridge to the next ({MOOR})",
}


def cited():
    return {"knife": KNIFE, "border": BORDER, "rosette": ROSETTE, "swirl": SWIRL}
