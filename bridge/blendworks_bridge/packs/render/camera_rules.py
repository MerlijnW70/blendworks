"""The photographic rules a camera stand is scored by, each a score from 0 to 1 with a stated weight.

- thirds: the subject's centre on a third of the frame, the rule of thirds (J. T. Smith, Remarks on Rural Scenery, 1797);
- anchor: something close in the lower part of the frame, a stone, a stem or a bank feature, that gives the view depth
  (the foreground interest of landscape photography: A. Adams, The Camera, 1980; the near-far composition);
- leading: lines in the frame, a shore, a river bank or a path, that run toward the subject;
- horizon: the horizon near a third rather than through the middle (Smith 1797; Freeman, The Photographer's Eye, 2007);
- light: the sun from the side or from behind the subject, which models form and rims it, over flat front light;
- mirror: with water in the scene, the subject's reflection in the frame: open water where the subject mirrored in it
  falls. A backlit subject over water that must show is a mirror shot: its reflection weighs MIRROR_BACKLIT, and a
  view that runs over more than camera_compose.MIRROR_SHORE metres of bank before the water scores less in proportion, since the bank's
  growth stands in front of the reflection.

The total is the weighted mean of the rules that apply; the weights below give the subject's placement and the light the
most say, the supporting rules less."""

import math

import numpy

from .camera_sight import OBJECT, WATER

WEIGHTS = {"thirds": 1.0, "light": 1.0, "mirror": 1.0, "horizon": 0.8, "anchor": 0.6, "leading": 0.6}
THIRD = 1.0 / 3.0
ABOVE = 1.1
MIRROR_BACKLIT = 2.0
ANCHOR_SHARE = 0.08
ANCHOR_REACH = 12.0
LEAD_LENGTH = 1.0
SUN_RELATIONS = ("backlit", "side", "front", "any")


def thirds(centre):
    """1 with the subject's centre on a crossing of the thirds, falling to 0 a third of the half frame away."""
    u, v = centre
    distance = min(math.hypot(u - pu, v - pv) for pu in (-THIRD, THIRD) for pv in (-THIRD, THIRD))
    across = min(abs(u - pu) for pu in (-THIRD, THIRD))
    return float(max(0.0, 1.0 - min(distance, 1.5 * across) / THIRD))


def horizon(value, target):
    """1 with the horizon at the target height in the frame (v), falling to 0 a third of the half frame away; 0 when the
    horizon is out of the frame. With the target ABOVE the frame (a close view of the ground or the water), 1 when the
    horizon lies above the frame and 0 when it is in it."""
    if target >= 1.0:
        return 1.0 if value >= 1.0 else 0.0
    if abs(value) >= 1.0:
        return 0.0
    return float(max(0.0, 1.0 - abs(value - target) / THIRD))


def anchor(kinds, coords, distances, seen):
    """How much of the lower third of the frame shows a near object (closer than ANCHOR_REACH), against ANCHOR_SHARE."""
    lower = coords[:, 1] < -THIRD
    if not lower.any():
        return 0.0
    near = lower & (kinds == OBJECT) & (distances < ANCHOR_REACH)
    return float(min(1.0, float((near * seen).sum()) / lower.sum() / ANCHOR_SHARE))


def light(heading, toward_sun, relation):
    """How well the sun stands for the relation: backlit (ahead, against the view), side (across), front (behind the
    camera); any prefers side or back light. None without a sun."""
    if toward_sun is None:
        return None
    sun = numpy.asarray(toward_sun[:2], dtype=float)
    if numpy.linalg.norm(sun) < 1e-6:
        return None
    cosine = float(numpy.dot(heading, sun / numpy.linalg.norm(sun)))
    sine = math.sqrt(max(0.0, 1.0 - cosine * cosine))
    scores = {"backlit": max(0.0, cosine), "side": sine, "front": max(0.0, -cosine)}
    if relation == "any":
        return max(scores["backlit"], scores["side"])
    return scores[relation]


def mirror(kinds, coords, seen, span, rows):
    """The share of the subject's reflection in the frame (its columns span and rows, the subject mirrored in the water)
    that shows open water, each ray counted by the light the cover before it lets through."""
    under = (coords[:, 0] >= span[0]) & (coords[:, 0] <= span[1]) & (coords[:, 1] >= rows[0]) & (coords[:, 1] <= rows[1])
    if not under.any():
        return 0.0
    return float(((kinds[under] == WATER) * seen[under]).mean())


def leading(frame, segments, centre):
    """How strongly the lines in the lower two thirds of the frame run toward the subject: each piece's alignment with
    the way to the subject, weighted by its length in the frame, times how much line there is against LEAD_LENGTH.
    segments is an (n, 2, 3) array of line pieces."""
    if not len(segments):
        return 0.0
    coords, depth = frame.project(segments.reshape(-1, 3))
    coords, depth = coords.reshape(-1, 2, 2), depth.reshape(-1, 2)
    middle = coords.mean(axis=1)
    piece = coords[:, 1] - coords[:, 0]
    toward = numpy.asarray(centre) - middle
    length = numpy.linalg.norm(piece, axis=1)
    reach = numpy.linalg.norm(toward, axis=1)
    keep = (depth > 0.0).all(axis=1) & (numpy.abs(middle) <= 1.0).all(axis=1) & (middle[:, 1] <= THIRD) & (length > 1e-6) & (reach > 1e-6)
    if not keep.any():
        return 0.0
    alignment = numpy.abs((piece[keep] * toward[keep]).sum(axis=1)) / length[keep] / reach[keep]
    total = float(length[keep].sum())
    return float((alignment * length[keep]).sum() / total * min(1.0, total / LEAD_LENGTH))


def weights(must_see, relation):
    """The weights, with the reflection weighted MIRROR_BACKLIT when water must show and the light comes from behind the
    subject: the mirror shot, where the backlit subject's reflection is the picture."""
    found = dict(WEIGHTS)
    if "water" in must_see and relation == "backlit":
        found["mirror"] = MIRROR_BACKLIT
    return found


def total(scores, weighting=None):
    """The weighted mean of the scores that apply (not None)."""
    weighting = weighting or WEIGHTS
    used = {name: value for name, value in scores.items() if value is not None}
    weight = sum(weighting[name] for name in used)
    return sum(weighting[name] * value for name, value in used.items()) / weight if weight else 0.0
