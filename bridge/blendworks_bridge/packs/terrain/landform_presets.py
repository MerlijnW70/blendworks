"""Settings of each landform kind: the geology it stands on and the forces that shaped it, with the sources of the values."""

SOURCES = {
    "blakey2008": "Blakey, R. and Ranney, W. (2008) Ancient Landscapes of the Colorado Plateau. Grand Canyon Association (cliff-forming sandstones 60-300 m thick over slope-forming shales and siltstones)",
    "benn2010": "Benn, D. I. and Evans, D. J. A. (2010) Glaciers and Glaciation, 2nd ed. (Pleistocene snowlines lay 600-1200 m below today's; valley glaciers occupied the Alps for roughly 100 kyr of the last glacial cycle)",
    "trenhaile2002": "Trenhaile, A. S. (2002) Rock coasts, with particular emphasis on shore platforms. Geomorphology 48:7-22 (headlands stand where resistant beds meet the sea and bays open in weak ones, along the strike of the rocks)",
    "fairbanks1989": "Fairbanks, R. G. (1989) A 17,000-year glacio-eustatic sea level record. Nature 342:637-642 (sea level rose about 120 m since the last glacial maximum, drowning river valleys into bays)",
    "trenhaile1987": "Trenhaile, A. S. (1987) The Geomorphology of Rock Coasts. Oxford (cliff retreat over the Holocene sea-level stand of about 6 kyr; storm breakers 2-6 m on exposed coasts)",
    "pye2009": "Pye, K. and Tsoar, H. (2009) Aeolian Sand and Sand Dunes (barchans where sand cover is thin, transverse ridges where it is thick, linear dunes under bimodal winds)",
    "werner1995": "Werner, B. T. (1995) Eolian dunes: computer simulations and attractor interpretation. Geology 23:1107-1110 (dune patterns emerge from a random sand sheet after thousands of slab moves per cell)",
    "dean1991": "Dean, R. G. (1991) Equilibrium beach profiles (beach sand median diameters of 0.15-0.5 mm)",
}

PLATEAU_SEQUENCE = [
    {"lithology": "sandstone", "thickness": 60.0}, {"lithology": "shale", "thickness": 50.0},
    {"lithology": "sandstone", "thickness": 30.0}, {"lithology": "shale", "thickness": 40.0},
    {"lithology": "siltstone", "thickness": 40.0}, {"lithology": "shale", "thickness": 100.0},
]
COAST_SEQUENCE = [
    {"lithology": "sandstone", "thickness": 160.0}, {"lithology": "shale", "thickness": 90.0},
    {"lithology": "limestone", "thickness": 120.0}, {"lithology": "shale", "thickness": 110.0},
]

PRESETS = {
    "escarpment": {
        "builder": "escarpment", "sources": ("blakey2008",), "size": 3000.0, "cell": 10.0,
        "geology": {"layers": PLATEAU_SEQUENCE}, "plateau": 320.0, "tilt": 0.002, "steps": 60, "courant": 30.0,
        "fluvial": {"uplift_rate": 1e-5, "uplift_shape": "block", "erodibility": 2e-5, "base_level": ["south"], "diffusivity": 0.005,
                    "critical_slope": 1.25, "channel_area": 2e4},
    },
    "mountain_valley": {
        "builder": "mountain_valley", "sources": ("benn2010",), "size": 15000.0, "cell": 50.0, "range": "young_alpine",
        "base_level": ["south", "north", "east", "west"], "fluvial": {"uplift_shape": "dome", "along": 0.0},
        "geology": {"layers": [{"lithology": "granite", "thickness": 5000.0}]},
    },
    "glacial_valley": {
        "builder": "glacial_valley", "sources": ("benn2010",), "size": 15000.0, "cell": 50.0, "range": "young_alpine",
        "base_level": ["south", "north", "east", "west"], "fluvial": {"uplift_shape": "dome", "along": 0.0},
        "geology": {"layers": [{"lithology": "granite", "thickness": 5000.0}]},
        "equilibrium_shares": [0.55] * 4 + [0.6, 0.65, 0.7], "stage_years": 10000.0,
    },
    "cliff_coast": {
        "builder": "cliff_coast", "sources": ("trenhaile1987", "trenhaile2002", "dean1991", "fairbanks1989"), "size": 1500.0, "cell": 5.0,
        "geology": {"layers": COAST_SEQUENCE, "dip": 75.0, "dip_direction": 5.0}, "plateau": 60.0, "tilt": 0.01, "steps": 12, "courant": 30.0,
        "fluvial": {"uplift_rate": 1e-5, "uplift_shape": "block", "erodibility": 2e-5, "diffusivity": 0.005, "critical_slope": 1.25, "channel_area": 5e3},
        "drowned_percent": 12.0, "joint_angles": [20.0, 110.0], "waves": {"height": 3.0, "direction": 90.0},
        "wave_years": 6000.0, "sand_volume": 4e4, "grain_mm": 0.3, "sheltered_below": 0.6,
    },
    "dunes": {
        "builder": "dunes", "sources": ("pye2009", "werner1995"), "size": 1600.0, "cell": 8.0,
        "geology": {"layers": [{"lithology": "sandstone", "thickness": 100.0}]},
        "sand_supply": 10.0, "supply_spread": 2.0, "winds": [[0.0, 1.0]], "years": 8000.0,
    },
}
