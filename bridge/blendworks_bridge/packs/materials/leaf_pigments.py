"""Leaf colour from pigment content: chlorophyll, carotenoids, anthocyanins and brown pigments adding their absorbance in a leaf body."""

import functools

import numpy

from .leaf_optics import OPTICS

SURFACE = 0.04
BODY = 0.45
BODY_SOURCE = ("a leaf reflects about 4 % at its waxy surface (Vanderbilt and Grant 1985, IEEE TGRS 23) and a pigment-free leaf body about "
               "45 % across the visible (Jacquemoud and Baret 1990, PROSPECT with N 1.5); pigments add their absorbance per band")
MEASURED_LEAVES = {
    "green": {"reflectance": OPTICS["broadleaf"]["reflectance"], "pigments": {"chlorophyll": 40.0, "carotenoid": 9.0},
              "source": "LOPEX93 deciduous leaves (Hosgood et al. 1994), chlorophyll a+b 40 ug/cm2, carotenoids 9 ug/cm2"},
    "yellow": {"reflectance": (0.38, 0.3, 0.07), "pigments": {"chlorophyll": 2.0, "carotenoid": 5.5},
               "source": "yellow senescent maple and birch leaves (Gitelson, Merzlyak and Chivkunova 2001, Photochemistry and Photobiology 74; Merzlyak et al. 1999)"},
    "red": {"reflectance": (0.25, 0.06, 0.05), "pigments": {"chlorophyll": 2.0, "carotenoid": 5.5, "anthocyanin": 10.0},
            "source": "red senescent leaves with 10 nmol/cm2 anthocyanins (Gitelson, Merzlyak and Chivkunova 2001)"},
    "brown": {"reflectance": OPTICS["litter"]["reflectance"], "pigments": {"carotenoid": 2.0, "brown": 1.0},
              "source": "brown dead leaves, LOPEX93 (Hosgood et al. 1994); brown pigments in arbitrary units"},
}
PIGMENTS = ("chlorophyll", "carotenoid", "anthocyanin", "brown")
PIGMENT_PATH = {
    "chlorophyll": (40.0, 2.0), "carotenoid": (9.0, 5.5),
    "source": ("during autumn senescence chlorophyll falls to a few percent while carotenoids are largely kept, and some species make "
               "anthocyanins (Lee, O'Keefe, Holbrook and Feild 2003, Ecological Research 18; Sanger 1971, Ecology 52)"),
}


def absorbance(reflectance):
    return -numpy.log((numpy.asarray(reflectance, dtype=float) - SURFACE) / BODY)


@functools.lru_cache(maxsize=1)
def specific_absorbance():
    green, yellow = MEASURED_LEAVES["green"], MEASURED_LEAVES["yellow"]
    system = numpy.array([[green["pigments"]["chlorophyll"], green["pigments"]["carotenoid"]],
                          [yellow["pigments"]["chlorophyll"], yellow["pigments"]["carotenoid"]]])
    chlorophyll, carotenoid = numpy.linalg.solve(system, numpy.stack([absorbance(green["reflectance"]), absorbance(yellow["reflectance"])]))
    found = {"chlorophyll": chlorophyll, "carotenoid": carotenoid}
    for pigment, leaf in (("anthocyanin", "red"), ("brown", "brown")):
        measured = MEASURED_LEAVES[leaf]
        rest = sum(found[name] * amount for name, amount in measured["pigments"].items() if name != pigment)
        found[pigment] = (absorbance(measured["reflectance"]) - rest) / measured["pigments"][pigment]
    return {name: numpy.maximum(found[name], 0.0) for name in PIGMENTS}


def reflectance(pigments):
    coefficients = specific_absorbance()
    total = sum(coefficients[name] * amount for name, amount in pigments.items())
    return SURFACE + BODY * numpy.exp(-total)


def pigments_at(progress, anthocyanin, browning):
    share = float(numpy.clip(progress, 0.0, 1.0))
    start, end = PIGMENT_PATH["chlorophyll"], PIGMENT_PATH["carotenoid"]
    return {"chlorophyll": start[0] + (start[1] - start[0]) * share, "carotenoid": end[0] + (end[1] - end[0]) * share,
            "anthocyanin": anthocyanin * share, "brown": browning * share * share}


LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])


def shifted(green_colour, measured):
    green = numpy.asarray(green_colour[:3], dtype=float)
    reference = reflectance(MEASURED_LEAVES["green"]["pigments"])
    brightness = float(green @ LUMINANCE) / float(reference @ LUMINANCE)
    return [round(float(value), 4) for value in numpy.clip(green + (measured - reference) * brightness, 0.0, 1.0)]


def species_colour(green_colour, progress, anthocyanin, browning):
    return shifted(green_colour, reflectance(pigments_at(progress, anthocyanin, browning)))

