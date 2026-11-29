"""Measured fabric properties: areal weight, KES-F bending, shear and tensile values, thickness, weave and drape ranges."""

GRAM_FORCE = 9.80665e-3
DEGREE = 3.141592653589793 / 180.0
KES_LOAD = 500.0 * GRAM_FORCE / 0.01
SOURCES = {
    "kawabata1980": "Kawabata, S. (1980). The Standardization and Analysis of Hand Evaluation, 2nd ed. Textile Machinery Society of Japan.",
    "hu1998": "Hu, J. and Chan, Y.-F. (1998). Effect of fabric mechanical properties on drape. Textile Research Journal 68(1), 57-64.",
    "cusick1968": "Cusick, G. E. (1968). The measurement of fabric drape. Journal of the Textile Institute 59(6), 253-260.",
    "iso9073": "ISO 9073-9:2008 and BS 5058:1973, drape coefficient of a 300 mm specimen on a 180 mm support disc.",
    "sadeghi2013": "Sadeghi, I., Bisker, O., De Deken, J. and Jensen, H. W. (2013). A practical microcylinder appearance model for cloth rendering. ACM Transactions on Graphics 32(2), 14.",
    "irawan2012": "Irawan, P. and Marschner, S. (2012). Specular reflection from woven cloth. ACM Transactions on Graphics 31(1), 11.",
    "zeltner2022": "Zeltner, T., Burley, B. and Chiang, M. J.-Y. (2022). Practical multiple-scattering sheen using linearly transformed cosines. SIGGRAPH Talks.",
    "peirce1930": "Peirce, F. T. (1930). The handle of cloth as a measurable quantity. Journal of the Textile Institute 21, T377-T416.",
    "bergou2006": "Bergou, M., Wardetzky, M., Harmon, D., Zorin, D. and Grinspun, E. (2006). A quadratic bending model for inextensible surfaces. Symposium on Geometry Processing.",
    "macklin2019": "Macklin, M. et al. (2019). Small steps in physics simulation. Symposium on Computer Animation.",
    "retail_sizes": "Standard household textile sizes sold by retailers: tablecloths in inches (52x52 to 90x132), curtain drops 84 to 108 in, European rug sizes 120x170 to 240x340 cm, throws 50x60 in, towels 50x90 and 70x140 cm.",
    "curtain_hanging": "Curtain hanging practice of makers and retailers: rod brackets project 8 to 15 cm (3 to 6 in) from the wall, clear of the sill and frame; sill length ends about 1 cm (1/2 in) above the sill, apron length about 10 cm (4 in) below it, floor length about 1 cm (1/2 in) above the floor.",
    "rug_bending": "Rug bending rigidity as a backed plate, B = E t^3 / 12: latex-backed tufted rugs E about 1 MPa at 11 mm (0.1 N m), low pile 6.5 mm (0.02 N m), a flatweave about 0.5 MPa at 4 mm (0.003 N m).",
    "iso2424": "ISO 2424:2007 Textile floor coverings, vocabulary; pile heights and total thicknesses of tufted, low-pile and flatweave rugs as published by makers: tufted 8 to 15 mm, low pile 5 to 8 mm, flatweave 3 to 5 mm.",
}
FABRIC_SOURCES = {"weight": "kawabata1980", "bending": "kawabata1980", "shear": "kawabata1980", "extension": "kawabata1980",
                  "thickness": "kawabata1980", "drape": "hu1998"}
FABRICS = {
    "silk": {
        "weight": 60.0, "bending": (0.03, 0.022), "shear": 0.35, "extension": 6.0, "thickness": 0.00018,
        "friction": 0.25, "drape": (0.18, 0.42),
        "note": "Silk habotai and crepe de chine: very low bending and shear rigidity.",
    },
    "cotton": {
        "weight": 125.0, "bending": (0.16, 0.12), "shear": 0.9, "extension": 4.0, "thickness": 0.0003,
        "friction": 0.45, "drape": (0.33, 0.65),
        "note": "Cotton poplin and shirting.",
    },
    "linen": {
        "weight": 200.0, "bending": (0.45, 0.35), "shear": 1.6, "extension": 3.0, "thickness": 0.00045,
        "friction": 0.5, "drape": (0.5, 0.85),
        "note": "Medium-weight table and furnishing linen: crisp, slubbed yarns.",
    },
    "wool": {
        "weight": 250.0, "bending": (0.18, 0.15), "shear": 0.6, "extension": 8.0, "thickness": 0.0006,
        "friction": 0.55, "drape": (0.28, 0.6),
        "note": "Worsted wool suiting and light flannel: heavy for its low bending rigidity.",
    },
    "denim": {
        "weight": 400.0, "bending": (2.0, 1.4), "shear": 3.0, "extension": 4.0, "thickness": 0.0009,
        "friction": 0.6, "drape": (0.62, 0.95),
        "note": "12 oz cotton denim, 3/1 twill.",
    },
    "velvet": {
        "weight": 300.0, "bending": (0.3, 0.25), "shear": 1.0, "extension": 5.0, "thickness": 0.0016,
        "friction": 0.65, "drape": (0.35, 0.68),
        "note": "Cotton furnishing velvet: a cut pile on a plain ground.",
    },
    "fleece": {
        "weight": 280.0, "bending": (0.15, 0.12), "shear": 0.4, "extension": 25.0, "thickness": 0.003,
        "friction": 0.7, "drape": (0.22, 0.55),
        "note": "Polyester polar fleece: a brushed knit, stretchy and thick.",
    },
}
NAMES = tuple(FABRICS)


def entry(name):
    return FABRICS[name]


def bending_si(name):
    """Warp and weft bending rigidity B per unit width in N m, from KES-FB2 gf cm^2/cm."""
    return tuple(value * GRAM_FORCE * 1e-4 / 1e-2 for value in FABRICS[name]["bending"])


def shear_si(name):
    """In-plane shear rigidity G in N/m per radian, from KES-FB1 gf/cm per degree."""
    return FABRICS[name]["shear"] * GRAM_FORCE / 0.01 / DEGREE


def tension_si(name):
    """Secant tensile stiffness per unit width in N/m: the KES-FB1 load of 500 gf/cm over its extension EMT."""
    return KES_LOAD / (FABRICS[name]["extension"] / 100.0)


def areal_density(name):
    return FABRICS[name]["weight"] / 1000.0


def bending_length(name):
    """Peirce bending length c = (B / W)^(1/3) in metres, W the weight per unit area in N/m^2."""
    stiffness = sum(bending_si(name)) / 2.0
    return (stiffness / (areal_density(name) * 9.81)) ** (1.0 / 3.0)


def mechanics(name, overrides=None):
    """The solver's properties of a fabric in SI units, with any given overrides."""
    data = FABRICS[name]
    warp, weft = bending_si(name)
    result = {"density": areal_density(name), "bending_warp": warp, "bending_weft": weft, "shear": shear_si(name),
              "tension": tension_si(name), "thickness": data["thickness"], "friction": data["friction"]}
    result.update(overrides or {})
    return result
