import math

import numpy

from ..materials.product_optics import absorption
from .glass_colour import per_wt
from .glass_data import glass_type

LINE_D, LINE_F, LINE_C = 0.5876, 0.4861, 0.6563
BAND_EDGES_NM = (400.0, 445.0, 480.0, 515.0, 550.0, 585.0, 620.0, 700.0)
SPECTRUM_SOURCE = ("C. Wyman, P.-P. Sloan, P. Shirley, Simple analytic approximations to the CIE XYZ colour matching functions, JCGT 2(2) 2013 "
                   "(multi-lobe fit); IEC 61966-2-1 sRGB primaries for XYZ to linear RGB")
XYZ_TO_RGB = numpy.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
BASE_ABSORPTION = {"cristallo": "low_iron", "soda_lime": "soda_lime", "borosilicate": "low_iron"}


def lobe(wavelength, mean, low, high):
    width = numpy.where(wavelength < mean, low, high)
    return numpy.exp(-0.5 * ((wavelength - mean) * width) ** 2)


def colour_matching(wavelength):
    x = 1.056 * lobe(wavelength, 599.8, 0.0264, 0.0323) + 0.362 * lobe(wavelength, 442.0, 0.0624, 0.0374) - 0.065 * lobe(wavelength, 501.1, 0.0490, 0.0382)
    y = 0.821 * lobe(wavelength, 568.8, 0.0213, 0.0247) + 0.286 * lobe(wavelength, 530.9, 0.0613, 0.0322)
    z = 1.217 * lobe(wavelength, 437.0, 0.0845, 0.0278) + 0.681 * lobe(wavelength, 459.0, 0.0385, 0.0725)
    return numpy.stack([x, y, z], axis=-1)


def spectral_bands():
    weights, centres = [], []
    for low, high in zip(BAND_EDGES_NM[:-1], BAND_EDGES_NM[1:]):
        wavelength = numpy.linspace(low, high, 32)
        xyz = colour_matching(wavelength).mean(axis=0) * (high - low)
        weights.append(numpy.maximum(XYZ_TO_RGB @ xyz, 0.0))
        centres.append((low + high) / 2.0)
    weights = numpy.array(weights)
    weights /= weights.sum(axis=0, keepdims=True)
    return [{"wavelength_nm": centre, "rgb": [round(float(value), 6) for value in row]} for centre, row in zip(centres, weights)]


def cauchy(name):
    entry = glass_type(name)
    spread = (entry["n_d"] - 1.0) / entry["abbe"]
    b = spread / (1.0 / LINE_F ** 2 - 1.0 / LINE_C ** 2)
    return entry["n_d"] - b / LINE_D ** 2, b


def index_at(name, wavelength_nm):
    a, b = cauchy(name)
    return a + b / (wavelength_nm / 1000.0) ** 2


def band_indices(name):
    return [dict(band, ior=round(index_at(name, band["wavelength_nm"]), 6)) for band in spectral_bands()]


def body_absorption(name, oxides=None):
    tint = glass_type(name).get("tint")
    if tint is not None:
        base = sum(share * numpy.array(oxide_coefficients(oxide)) for oxide, share in tint.items())
    else:
        base = numpy.array(absorption(BASE_ABSORPTION[name]))
    for oxide, share in (oxides or {}).items():
        base = base + share * numpy.array(oxide_coefficients(oxide))
    return [float(value) for value in base]


def oxide_coefficients(oxide):
    return per_wt(oxide)


def transmittance(coefficients, thickness):
    return [math.exp(-value * thickness) for value in coefficients]


REFERENCE_THICKNESS = 0.003


def linear_to_srgb(value):
    value = min(max(value, 0.0), 1.0)
    return 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1.0 / 2.4) - 0.055


def seen_colour(coefficients, thickness=REFERENCE_THICKNESS):
    passed = transmittance(coefficients, thickness)
    return {"thickness_mm": round(thickness * 1000.0, 2), "transmittance": [round(value, 4) for value in passed],
            "srgb": [round(linear_to_srgb(value), 3) for value in passed],
            "hex": "#" + "".join(f"{int(round(linear_to_srgb(value) * 255)):02x}" for value in passed)}
