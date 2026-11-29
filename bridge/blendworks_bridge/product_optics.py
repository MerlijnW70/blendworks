"""Measured optics of product materials: metal (n, k), glass absorption and dispersion, polymer indices, and class ranges."""

import cmath
import math

WAVELENGTHS_UM = (0.611, 0.549, 0.464)
GREEN = 1
GLTF_DISPERSION_SCALE = 20.0
F82_COSINE = 1.0 / 7.0

METALS = {
    "chrome": {"n": (3.1786, 3.18, 2.447), "k": (3.30, 3.33, 3.205), "source": "johnson_christy_1974"},
    "stainless": {"n": (2.2763, 2.0403, 1.7319), "k": (4.0095, 3.6675, 3.2015), "source": "karlsson_ribbing_1982"},
    "aluminium": {"n": (1.3195, 1.0109, 0.6825), "k": (7.3068, 6.6157, 5.6230), "source": "rakic_1995"},
    "copper": {"n": (0.3669, 1.0162, 1.2464), "k": (3.1213, 2.5785, 2.4520), "source": "johnson_christy_1972"},
    "iron": {"n": (2.8903, 2.95, 2.642), "k": (3.0397, 2.93, 2.8025), "source": "johnson_christy_1974"},
}

SODA_LIME_FORMULA = (1.5130, -0.003169, 2.0, 0.003962, -2.0)
GLASSES = {
    "soda_lime": {"k": (5.293e-7, 2.179e-7, 1.681e-7), "source": "rubin_1985_clear"},
    "low_iron": {"k": (1.141e-7, 4.605e-8, 3.481e-8), "source": "rubin_1985_low_iron"},
    "green": {"k": (2.535e-6, 1.164e-6, 8.604e-7), "source": "rubin_1985_green"},
    "bronze": {"k": (3.934e-6, 3.762e-6, 4.411e-6), "source": "rubin_1985_bronze"},
    "grey": {"k": (6.663e-6, 4.963e-6, 4.533e-6), "source": "rubin_1985_grey"},
}

POLYMERS = {
    "polystyrene": {"sellmeier": (1.4435, 0.020216), "k": (6.31e-7, 5.77e-7, 6.08e-7), "source": "sultanova_2009"},
    "polycarbonate": {"sellmeier": (1.4182, 0.021304), "k": (4.37e-7, 4.06e-7, 2.41e-7), "source": "sultanova_2009"},
    "pet": {"ior": 1.5733, "k": (1.29e-6, 1.321e-6, 1.362e-6), "source": "zhang_2020"},
    "pmma": {"sellmeier": (1.1819, 0.011313), "source": "sultanova_2009"},
}
ANODIC_OXIDE_IOR = 1.683
GLAZE = "soda_lime"

SOURCES = {
    "johnson_christy_1972": "P. B. Johnson, R. W. Christy, Optical constants of the noble metals, Phys. Rev. B 6, 4370 (1972)",
    "johnson_christy_1974": "P. B. Johnson, R. W. Christy, Optical constants of transition metals, Phys. Rev. B 9, 5056 (1974)",
    "rakic_1995": "A. D. Rakic, Algorithm for the determination of intrinsic optical constants of metal films: application to aluminum, Appl. Opt. 34, 4755 (1995)",
    "karlsson_ribbing_1982": "B. Karlsson, C. G. Ribbing, Optical constants and spectral selectivity of stainless steel and its oxides, J. Appl. Phys. 53, 6340 (1982)",
    "rubin_1985_clear": "M. Rubin, Optical properties of soda lime silica glasses, Sol. Energy Mater. 12, 275 (1985): clear",
    "rubin_1985_low_iron": "M. Rubin (1985): low-iron",
    "rubin_1985_green": "M. Rubin (1985): green",
    "rubin_1985_bronze": "M. Rubin (1985): bronze",
    "rubin_1985_grey": "M. Rubin (1985): grey",
    "sultanova_2009": "N. Sultanova, S. Kasarova, I. Nikolov, Dispersion properties of optical polymers, Acta Phys. Pol. A 116, 585 (2009)",
    "zhang_2020": "X. Zhang et al., Complex refractive indices measurements of polymers in visible and near-infrared bands, Appl. Opt. 59, 2337 (2020)",
    "boidin_2016": "R. Boidin et al., Pulsed laser deposited alumina thin films, Ceram. Int. 42, 1177 (2016)",
    "hoffman_2019": "N. Hoffman, Fresnel equations considered harmful, EGSR 2019 (the F82-tint model of the Principled BSDF)",
    "adobe_pbr_2018": "W. McDermott, The PBR Guide, Adobe (2018): albedo 30 to 240 sRGB for dielectrics, 180 to 255 sRGB for metals",
    "rtr4_table_9_1": "T. Akenine-Moller et al., Real-Time Rendering, 4th ed. (2018), Table 9.1: dielectric F0 from 0.02 (water) to 0.08 (gems)",
}


def srgb_to_linear(value):
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


DIELECTRIC_ALBEDO = (srgb_to_linear(30.0 / 255.0), srgb_to_linear(240.0 / 255.0))
METAL_F0 = (srgb_to_linear(180.0 / 255.0), 1.0)
DIELECTRIC_F0 = (0.02, 0.08)
ROUGHNESS_CLASSES = {
    "mirror": (0.0, 0.1),
    "glossy": (0.0, 0.25),
    "satin": (0.1, 0.45),
    "frosted": (0.2, 0.6),
    "matte": (0.3, 0.8),
    "rough": (0.5, 1.0),
}


def conductor_fresnel(n, k, cosine):
    """Unpolarised Fresnel reflectance of a conductor of complex index n + ik in vacuum at incidence cosine."""
    index = complex(n, k)
    sine2 = 1.0 - cosine * cosine
    transmitted = cmath.sqrt(1.0 - sine2 / (index * index))
    s = (cosine - index * transmitted) / (cosine + index * transmitted)
    p = (index * cosine - transmitted) / (index * cosine + transmitted)
    return 0.5 * (abs(s) ** 2 + abs(p) ** 2)


def normal_reflectance(n, k):
    return ((n - 1.0) ** 2 + k * k) / ((n + 1.0) ** 2 + k * k)


def schlick(f0, cosine):
    return f0 + (1.0 - f0) * (1.0 - cosine) ** 5


def f82_tint(n, k):
    """Tint of the F82-tint model (Hoffman 2019) that makes it meet the exact Fresnel curve at cos = 1/7."""
    return min(1.0, conductor_fresnel(n, k, F82_COSINE) / schlick(normal_reflectance(n, k), F82_COSINE))


def metal_parameters(metal):
    entry = METALS[metal]
    pairs = list(zip(entry["n"], entry["k"]))
    return {"base_color": [normal_reflectance(n, k) for n, k in pairs], "specular_tint": [f82_tint(n, k) for n, k in pairs], "source": entry["source"]}


def dielectric_f0(ior):
    return ((ior - 1.0) / (ior + 1.0)) ** 2


def soda_lime_index(wavelength_um):
    c = SODA_LIME_FORMULA
    return c[0] + c[1] * wavelength_um ** c[2] + c[3] * wavelength_um ** c[4]


def abbe_number():
    d, f, c = soda_lime_index(0.5876), soda_lime_index(0.4861), soda_lime_index(0.6563)
    return (d - 1.0) / (f - c)


def glass_ior():
    return soda_lime_index(WAVELENGTHS_UM[GREEN])


def absorption(glass):
    """Absorption coefficients in 1/m from the extinction coefficient: alpha = 4 pi k / wavelength."""
    return [4.0 * math.pi * k / (wavelength * 1e-6) for k, wavelength in zip(GLASSES[glass]["k"], WAVELENGTHS_UM)]


def absorption_from_transmittance(transmittance, thickness):
    return [-math.log(max(value, 1e-6)) / thickness for value in transmittance]


def transmittance(coefficients, thickness):
    """Beer-Lambert internal transmittance through a path of thickness metres."""
    return [math.exp(-value * thickness) for value in coefficients]


def polymer_ior(polymer):
    entry = POLYMERS[polymer]
    if "ior" in entry:
        return entry["ior"]
    strength, resonance = entry["sellmeier"]
    square = WAVELENGTHS_UM[GREEN] ** 2
    return math.sqrt(1.0 + strength * square / (square - resonance))


def polymer_absorption(polymer):
    """Absorption in 1/m of the bare polymer from its extinction coefficient measured by Zhang et al. (2020)."""
    return [4.0 * math.pi * k / (wavelength * 1e-6) for k, wavelength in zip(POLYMERS[polymer]["k"], WAVELENGTHS_UM)]


def gltf_dispersion():
    return GLTF_DISPERSION_SCALE / abbe_number()
