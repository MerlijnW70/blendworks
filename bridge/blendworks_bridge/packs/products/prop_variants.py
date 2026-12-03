"""Seeded variants of a prop family: styles and dimensions drawn inside the cited ranges, with overrides."""

import random

from ...core.errors import bad_args
from .prop_standards import TYPES, ranges_of


class Variant:
    def __init__(self, kind, seed, styles, dims, ranges):
        self.kind = kind
        self.seed = seed
        self.styles = styles
        self.dims = dims
        self.ranges = ranges
        self.rng = random.Random(f"{kind}:{seed}:shape")

    def __getitem__(self, key):
        return self.dims[key]

    def style(self, key):
        return self.styles[key]

    def uniform(self, low, high):
        """A further seeded draw for a part shape; the default variant takes the middle."""
        if self.seed is None:
            return 0.5 * (low + high)
        return self.rng.uniform(low, high)

    def report(self):
        return {
            "kind": self.kind,
            "seed": self.seed,
            "styles": dict(self.styles),
            "dimensions": {key: round(value, 6) for key, value in self.dims.items()},
            "ranges": {key: [param.low, param.high, param.source] for key, param in self.ranges.items()},
        }


def chosen_styles(kind, rng, asked):
    spec = TYPES[kind]["styles"]
    unknown = sorted(set(asked) - set(spec))
    if unknown:
        raise bad_args(f"{kind} has no style {', '.join(unknown)}; it has {', '.join(sorted(spec))}")
    styles = {}
    for name, options in spec.items():
        if name in asked:
            value = asked[name]
            matches = [option for option in options if str(option) == str(value)]
            if not matches:
                raise bad_args(f"style {name} of {kind} is one of {', '.join(str(option) for option in options)}")
            styles[name] = matches[0]
        else:
            styles[name] = options[0] if rng is None or name in TYPES[kind].get("fixed_styles", ()) else rng.choice(options)
    return styles


def drawn(param, rng, choices):
    if rng is None:
        return param.default
    if choices:
        inside = [value for value in choices if param.low <= value <= param.high]
        return rng.choice(inside)
    if param.high <= param.low:
        return param.low
    return rng.triangular(param.low, param.high, param.default)


def resolve(kind, seed, dimensions, styles):
    if kind not in TYPES:
        raise bad_args(f"unknown prop family {kind}; use one of {', '.join(TYPES)}")
    rng = None if seed is None else random.Random(f"{kind}:{seed}")
    chosen = chosen_styles(kind, rng, styles)
    ranges = ranges_of(kind, chosen)
    unknown = sorted(set(dimensions) - set(ranges))
    if unknown:
        raise bad_args(f"{kind} has no dimension {', '.join(unknown)}; it has {', '.join(sorted(ranges))}")
    choices = TYPES[kind].get("choices", {})
    dims = {}
    for name, param in ranges.items():
        value = drawn(param, rng, choices.get(name))
        if name in dimensions:
            value = float(dimensions[name])
            least = 0.0 if param.low == 0.0 else param.low * 0.25
            if value < least or value > param.high * 4.0:
                raise bad_args(f"{name} {value} is outside the buildable range {least} to {param.high * 4.0}")
        dims[name] = value
    return Variant(kind, seed, chosen, dims, ranges)
