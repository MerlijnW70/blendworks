import math

import numpy

STRANDS = {
    "splint": {"width": 0.022, "thickness": 0.0022, "shape": "rect", "sag_per_decade": 0.002, "gap": 0.002,
               "source": "ash or hickory splint 3/4-1 in wide and about 1/16 in thick (Alexander, Make a Chair from a Tree, 1978)"},
    "tape": {"width": 0.025, "thickness": 0.0015, "shape": "rect", "sag_per_decade": 0.006, "gap": 0.001,
             "source": "Shaker cotton chair tape 1 in (25 mm) wide (Shaker Workshops catalogue; estimate for the thickness)"},
    "cord": {"width": 0.0035, "thickness": 0.0035, "shape": "round", "sag_per_decade": 0.004, "gap": 0.0002,
             "source": "laced three-ply paper cord 3.5 mm (Lee Valley listing; second-hand), 1/8 in in Fine Woodworking"},
    "cane": {"width": 0.0025, "thickness": 0.0012, "shape": "rect", "sag_per_decade": 0.003, "gap": 0.006,
             "source": "medium rattan binder cane 2.5 mm wide, about 1.2 mm thick, woven open (estimate from caning suppliers)"},
    "rush": {"width": 0.008, "thickness": 0.008, "shape": "round", "sag_per_decade": 0.003, "gap": 0.0,
             "source": "twisted cattail rush coils about 8 mm thick (estimate)"},
}
PATTERNS = ("plain", "twill", "herringbone", "four_corner", "seven_step")
SAG_MOST = 0.03


def over(pattern, warp, weft):
    if pattern == "twill":
        return ((warp + weft) // 2) % 2 == 0
    if pattern == "herringbone":
        block = (weft // 4) % 2
        return ((warp + (weft if block == 0 else -weft)) // 2) % 2 == 0
    return (warp + weft) % 2 == 0


def sag_at(u, v, sag):
    return sag * math.sin(math.pi * min(max(u, 0.0), 1.0)) * math.sin(math.pi * min(max(v, 0.0), 1.0))


class SeatFrame:
    def __init__(self, front, right, back, left):
        self.front, self.right, self.back, self.left = front, right, back, left
        self.up = numpy.array([0.0, 0.0, 1.0])

    def front_at(self, u):
        a, b = self.front["ends"]
        return a + (b - a) * u

    def back_at(self, u):
        a, b = self.back["ends"]
        return a + (b - a) * u

    def side_at(self, side, v):
        a, b = side["ends"]
        return a + (b - a) * v


def oriented(rail, toward):
    a, b = rail["ends"]
    return rail if (b - a) @ toward >= 0.0 else dict(rail, ends=(b, a))


def seat_frame(rails):
    front, right, back, left = rails
    across = front["ends"][1] - front["ends"][0]
    front = oriented(front, across)
    back = oriented(back, across)
    depth = (back["ends"][0] + back["ends"][1]) / 2.0 - (front["ends"][0] + front["ends"][1]) / 2.0
    return SeatFrame(front, oriented(right, depth), back, oriented(left, depth))


def woven(crossings, u):
    if u <= crossings[0][0]:
        return crossings[0][1]
    if u >= crossings[-1][0]:
        return crossings[-1][1]
    for (u0, s0), (u1, s1) in zip(crossings, crossings[1:]):
        if u0 <= u <= u1:
            w = (1.0 - math.cos(math.pi * (u - u0) / max(u1 - u0, 1e-9))) / 2.0
            return s0 * (1.0 - w) + s1 * w
    return 0.0


def sag_depth(material, years):
    return min(STRANDS[material]["sag_per_decade"] * years / 10.0, SAG_MOST)
