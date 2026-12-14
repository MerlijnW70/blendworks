import math

from .plane2d import counter_clockwise


def straight(*corners):
    return {"outline": counter_clockwise([tuple(corner) for corner in corners]), "arcs": None}


def band(start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    along = (dx / length, dy / length)
    return length, along, (-along[1], along[0])


def at(start, along, across, s, t):
    return (start[0] + along[0] * s + across[0] * t, start[1] + along[1] * s + across[1] * t)


def repeats(length, pitch):
    count = int(math.floor(length / pitch + 1e-9))
    return count, (length - count * pitch) / 2.0


def teeth(start, along, across, count, offset, pitch, width):
    low = [at(start, along, across, offset + index * pitch, -width / 2.0) for index in range(count + 1)]
    high = [at(start, along, across, offset + (index + 0.5) * pitch, width / 2.0) for index in range(count)]
    chips = [straight(low[index], low[index + 1], high[index]) for index in range(count)]
    return chips + [straight(high[index], low[index + 1], high[index + 1]) for index in range(count - 1)]


def diamonds(start, along, across, count, offset, pitch, width):
    ends = [at(start, along, across, offset + index * pitch, 0.0) for index in range(count + 1)]
    tops = [at(start, along, across, offset + (index + 0.5) * pitch, width / 2.0) for index in range(count)]
    bottoms = [at(start, along, across, offset + (index + 0.5) * pitch, -width / 2.0) for index in range(count)]
    chips = []
    for index in range(count):
        chips += [straight(ends[index], ends[index + 1], tops[index]), straight(ends[index], bottoms[index], ends[index + 1])]
    return chips + between(tops, bottoms, ends[1:-1])


def between(tops, bottoms, joins):
    chips = []
    for index, join in enumerate(joins):
        chips += [straight(tops[index], join, tops[index + 1]), straight(bottoms[index], bottoms[index + 1], join)]
    return chips


def stars(start, along, across, count, offset, pitch, width):
    reach = min(pitch, width) / 2.0
    touching = pitch <= width
    ends = [at(start, along, across, offset + index * pitch, 0.0) for index in range(count + 1)]
    tops = [at(start, along, across, offset + (index + 0.5) * pitch, reach) for index in range(count)]
    bottoms = [at(start, along, across, offset + (index + 0.5) * pitch, -reach) for index in range(count)]
    chips = []
    for index in range(count):
        middle = offset + (index + 0.5) * pitch
        right = ends[index + 1] if touching else at(start, along, across, middle + reach, 0.0)
        left = ends[index] if touching else at(start, along, across, middle - reach, 0.0)
        points = [right, tops[index], left, bottoms[index]]
        centre = at(start, along, across, middle, 0.0)
        chips += [straight(centre, points[k], points[(k + 1) % 4]) for k in range(4)]
    return chips + (between(tops, bottoms, ends[1:-1]) if touching else [])


MOTIFS = {"teeth": teeth, "diamonds": diamonds, "stars": stars}


def border(element):
    length, along, across = band(element["start"], element["end"])
    count, offset = repeats(length, element["pitch"])
    return MOTIFS[element["motif"]](element["start"], along, across, count, offset, element["pitch"], element["width"])


def free_chip(element):
    return [straight(*element["corners"])]
