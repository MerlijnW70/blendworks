import math

OXIDES = {
    "cobalt": {"oxide": "CoO", "colour": "blue", "optical_density": [43.0, 33.0, 1.5],
               "source": "Bamford 1977 via J. M. Parker, Rev. Prog. Coloration 34 (2004) 26, Table 1: Co2+ 47.7 OD/cm per wt% at 590 nm; band envelope at 611, 549, 464 nm is an estimate (three 40 nm Gaussians)"},
    "copper": {"oxide": "CuO", "colour": "turquoise", "optical_density": [2.0, 0.7, 0.1],
               "source": "M. Cable, Z. Xiang, Glastech. Ber. 62 (1989) 382: Cu2+ 20.8-25.8 L/(mol cm) at 780 nm; envelope at 611, 549, 464 nm is an estimate"},
    "chromium": {"oxide": "Cr2O3", "colour": "green", "optical_density": [4.5, 0.6, 5.5],
                 "source": "Bamford 1977 via Parker 2004: Cr3+ 5.9 OD/cm per wt% at 650 nm and 6.4 at 450 nm; envelope is an estimate"},
    "manganese": {"oxide": "MnO2", "colour": "amethyst", "optical_density": [0.7, 2.6, 3.8],
                  "source": "Bamford 1977 via Parker 2004: Mn3+ 4 OD/cm per wt% at 490 nm; envelope is an estimate"},
}
OXIDES["iron_ferrous"] = {
    "oxide": "Fe2O3 total, mostly Fe2+ (reduced melt)", "colour": "green-blue", "optical_density": [0.45, 0.23, 0.2],
    "source": "estimate from M. Rubin, Sol. Energy Mater. 12 (1985) 275, green float glass extinction (0.23 / 0.12 / 0.10 OD/cm at 611 / 549 / 464 nm) "
              "for about 0.5 wt% Fe2O3; Fe2+ band at 1050 nm with its visible tail removing red (Bamford via Parker 2004)"}
OXIDES["iron_ferric"] = {
    "oxide": "Fe2O3 total, all Fe3+ (oxidised melt, as in lead crystal)", "colour": "faint yellow", "optical_density": [0.01, 0.02, 0.1],
    "source": "Bamford 1977 via J. M. Parker, Rev. Prog. Coloration 34 (2004) 26, Table 1: Fe3+ 1.3 OD/cm per wt% at 380 nm, weak bands at 420-435 nm; "
              "values at 611 / 549 / 464 nm are an estimate from the falling UV edge"}
LATTIMO = {
    "colour": [0.93, 0.93, 0.91],
    "mean_free_path": 0.000027,
    "source": "Mie estimate for SnO2 crystals 0.3 um at 2 vol% (lead-tin calx opal, M. Verita, Istituto Veneto 2013): mu_s about 1300 /cm, g 0.71, transport mean free path 27 um"
}


def per_wt(oxide):
    return [value * math.log(10.0) * 100.0 for value in OXIDES[oxide]["optical_density"]]

OPACIFIERS = {
    "tin": {"particle": "SnO2 0.3 um", "scattering_per_cm": [920.0, 1300.0, 1960.0], "anisotropy": 0.71},
    "antimonate": {"particle": "calcium antimonate 0.3 um", "scattering_per_cm": [1360.0, 1810.0, 2660.0], "anisotropy": 0.71},
    "arsenate": {"particle": "lead arsenate 0.3 um", "scattering_per_cm": [570.0, 840.0, 1280.0], "anisotropy": 0.72},
    "phosphate": {"particle": "Ca3(PO4)2 1 um", "scattering_per_cm": [230.0, 310.0, 440.0], "anisotropy": 0.96},
    "fluoride": {"particle": "CaF2 1 um", "scattering_per_cm": [60.0, 84.0, 125.0], "anisotropy": 0.96},
}
OPACIFIER_SOURCE = ("Mie scattering (Bohren-Huffman) of the particle in a matrix of n 1.50 at 2 vol%, at 650 / 550 / 450 nm, independent scattering, "
                    "scattering linear in the volume share; opacifier history after M. Verita, Istituto Veneto 2013")
OPACIFIER_REFERENCE_SHARE = 0.02
OPAL_ALBEDO = 0.97
OPAL_ALBEDO_SOURCE = "estimate: the clear matrix absorbs little over a scattering path of a few transport lengths"


def transport_lengths(opacifier, volume_share):
    entry = OPACIFIERS[opacifier]
    scale = volume_share / OPACIFIER_REFERENCE_SHARE
    return [1.0 / (value * 100.0 * scale * (1.0 - entry["anisotropy"])) for value in entry["scattering_per_cm"]]
