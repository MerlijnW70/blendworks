SOURCES = {
    "schott_llf1": "Schott optical glass data sheets, N-LLF1 / LLF1 light lead flint, about 24 % PbO (n_d 1.54814, V_d 45.75); via refractiveindex.info",
    "schott_lf5": "Schott optical glass data sheets, LF5 lead flint, about 30 % PbO (n_d 1.58144, V_d 40.85); via refractiveindex.info",
    "schott_borofloat": "Schott Borofloat 33 data sheet (n_d 1.4714, V_d 65.41, density 2.23 g/cm3)",
    "rubin_1985": "M. Rubin, Optical properties of soda lime silica glasses, Sol. Energy Mater. 12, 275 (1985)",
    "lyon_1974": "K. C. Lyon, Prediction of the viscosities of soda-lime silica glasses, J. Res. NBS 78A (1974), appendix B Fulcher constants (A in Pa s)",
    "nbs_srm_711": "NBS Misc. Publ. 260-11, Viscosity of a standard lead-silica glass (SRM 711, 45.3 wt% PbO)",
    "nist_srm_717a": "NIST SRM 717a certificate, high boron glass viscosity (2018), certified 880-1555 C",
    "lead_vft_estimate": "estimate: constants interpolated linearly in PbO content between Lyon 1974 soda-lime and SRM 711 (45.3 wt% PbO)",
    "directive_69_493": "Council Directive 69/493/EEC on crystal glass: lead crystal at least 24 % PbO, full lead crystal at least 30 % PbO, n_D at least 1.545",
    "venetian_cristallo": "Venetian cristallo is a soda-lime-silica glass made with purified plant ash and decoloured with manganese (Corning Museum of Glass, Glass Dictionary: cristallo)",
    "bidegaray_2019": "A.-I. Bidegaray et al., 50 shades of colour: how thickness, iron redox and manganese/antimony contents influence perceived and intrinsic colour in Roman glass, Archaeol. Anthropol. Sci. (2019): Roman natron glass of the 1st-4th c. with about 0.4-0.6 wt% Fe2O3; reduced iron gives the blue-green, manganese or antimony oxidise it to colourless; thin walls look nearly colourless, thick ones blue-green",
    "oxidised_iron_estimate": "lead crystal is melted oxidising (PbO, nitrate) from optical-grade low-iron sand, so its iron sits as Fe3+, absorbing in the near UV; 0.01 wt% Fe2O3 is an estimate for crystal batch",
    "density_estimate": "estimate: soda-lime 2.50, potash-lead 24 % PbO about 2.9-3.0, 30 % PbO about 3.1 g/cm3, interpolated between soda-lime and Schott lead flints",
}

GLASS_TYPES = {
    "soda_lime": {
        "n_d": 1.52338, "abbe": 63.94, "optics_source": "rubin_1985", "optics_proxy": "n(lambda) = 1.5130 - 0.003169 lambda^2 + 0.003962 / lambda^2 (lambda in um) at the d, F and C lines",
        "density": 2500.0, "density_source": "density_estimate",
        "vft": [-2.594, 4111.7, 280.3], "vft_source": "lyon_1974",
    },
    "cristallo": {
        "n_d": 1.52338, "abbe": 63.94, "optics_source": "rubin_1985", "optics_proxy": "soda-lime; cristallo is soda-lime decoloured with manganese",
        "density": 2500.0, "density_source": "density_estimate",
        "vft": [-2.594, 4111.7, 280.3], "vft_source": "lyon_1974",
        "iron_wt": 0.02, "iron_source": "venetian_cristallo",
    },
    "lead_crystal": {
        "n_d": 1.54814, "abbe": 45.75, "optics_source": "schott_llf1", "optics_proxy": "24 % PbO lead crystal (Directive 69/493/EEC)",
        "density": 2930.0, "density_source": "density_estimate",
        "vft": [-2.6009, 4184.4, 212.4], "vft_source": "lead_vft_estimate",
        "tint": {"iron_ferric": 0.01}, "tint_source": "oxidised_iron_estimate",
    },
    "full_lead_crystal": {
        "n_d": 1.58144, "abbe": 40.85, "optics_source": "schott_lf5", "optics_proxy": "30 % PbO full lead crystal (Directive 69/493/EEC)",
        "density": 3150.0, "density_source": "density_estimate",
        "vft": [-2.6026, 4202.6, 195.5], "vft_source": "lead_vft_estimate",
        "tint": {"iron_ferric": 0.01}, "tint_source": "oxidised_iron_estimate",
    },
    "roman_natron": {
        "n_d": 1.52338, "abbe": 63.94, "optics_source": "rubin_1985", "optics_proxy": "soda-lime-silica natron glass",
        "density": 2500.0, "density_source": "density_estimate",
        "vft": [-2.594, 4111.7, 280.3], "vft_source": "lyon_1974",
        "tint": {"iron_ferrous": 0.5}, "tint_source": "bidegaray_2019",
    },
    "roman_colourless": {
        "n_d": 1.52338, "abbe": 63.94, "optics_source": "rubin_1985", "optics_proxy": "soda-lime-silica natron glass decoloured with manganese or antimony",
        "density": 2500.0, "density_source": "density_estimate",
        "vft": [-2.594, 4111.7, 280.3], "vft_source": "lyon_1974",
        "tint": {"iron_ferric": 0.4}, "tint_source": "bidegaray_2019",
    },
    "borosilicate": {
        "n_d": 1.4714, "abbe": 65.41, "optics_source": "schott_borofloat",
        "density": 2230.0, "density_source": "schott_borofloat",
        "vft": [-2.5602, 4852.2, 192.462], "vft_source": "nist_srm_717a",
    },
}



def glass_type(name):
    if name not in GLASS_TYPES:
        raise KeyError(f"no glass type {name}; there are {', '.join(sorted(GLASS_TYPES))}")
    return GLASS_TYPES[name]
