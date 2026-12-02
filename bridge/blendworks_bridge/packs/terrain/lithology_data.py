"""Landscape-scale properties of rock types with their cited sources."""

SOURCES = {
    "stock1999": "Stock, J. D. and Montgomery, D. R. (1999) Geologic constraints on bedrock river incision using the stream power law. Journal of Geophysical Research 104(B3):4983-4993, doi:10.1029/98JB02139 (K spans 10^-7 in granite and volcanics to 10^-4 in mudstone, five orders with lithology)",
    "selby1980": "Selby, M. J. (1980) A rock mass strength classification for geomorphic purposes. Zeitschrift fur Geomorphologie 24:31-51 (strength-equilibrium slopes: very strong rock 60-90 degrees, strong 50-75, moderate 40-55, weak 30-45, very weak below 35)",
    "kokaly2017": "Kokaly, R. F. et al. (2017) USGS Spectral Library Version 7. USGS Data Series 1035, doi:10.3133/ds1035 (visible reflectance: sandstone 0.15-0.45, limestone 0.3-0.55, shale 0.08-0.2, granite 0.2-0.35, basalt under 0.1)",
    "gsa1991": "Geological Society of America (1991) Rock-Color Chart, Munsell notation of common rocks (sandstone 10YR 6/2 to 5YR 6/4, shale N4 to 5Y 4/1, limestone N7 to 5Y 7/2, basalt N2 to N3, granite 10YR 7/2 with N3 grains)",
    "carson1977": "Carson, M. A. (1977) Angles of repose, angles of shearing resistance and angles of talus slopes. Earth Surface Processes 2:363-380, doi:10.1002/esp.3290020405 (talus slopes stand at 34-38 degrees)",
    "campbell1967": "Campbell, C. V. (1967) Lamina, laminaset, bed and bedset. Sedimentology 8:7-26, doi:10.1111/j.1365-3091.1967.tb01301.x (beds: thin 3-10 cm, medium 10-30 cm, thick 30-100 cm, very thick above 1 m; laminae under 1 cm)",
    "heimsath1997": "Heimsath, A. M. et al. (1997) The soil production function and landscape equilibrium. Nature 388:358-361, doi:10.1038/41056 (production P0 exp(-h / h0), P0 about 0.08 mm/yr on granitic bedrock, h0 about 0.5 m)",
}

LITHOLOGIES = {
    "sandstone": {"bed": 1.0, "erodibility": 0.25, "cliff": (60.0, 78.0), "stone": "sandstone", "color": (0.3, 0.22, 0.14),
                  "production": 1.0, "sources": ("stock1999", "selby1980", "kokaly2017", "gsa1991")},
    "limestone": {"bed": 0.5, "erodibility": 0.2, "cliff": (65.0, 82.0), "stone": "limestone", "color": (0.4, 0.385, 0.355),
                  "production": 0.6, "sources": ("stock1999", "selby1980", "kokaly2017", "gsa1991")},
    "granite": {"bed": 0.0, "erodibility": 0.1, "cliff": (65.0, 85.0), "stone": "granite", "color": (0.3, 0.27, 0.22),
                "production": 1.0, "sources": ("stock1999", "selby1980", "kokaly2017", "heimsath1997")},
    "basalt": {"bed": 4.0, "erodibility": 0.15, "cliff": (62.0, 85.0), "stone": "basalt", "color": (0.06, 0.058, 0.055),
               "production": 0.8, "sources": ("stock1999", "selby1980", "kokaly2017", "gsa1991")},
    "siltstone": {"bed": 0.2, "erodibility": 1.5, "cliff": (40.0, 52.0), "stone": "sandstone", "color": (0.2, 0.17, 0.13),
                  "production": 1.5, "sources": ("stock1999", "selby1980", "kokaly2017")},
    "shale": {"bed": 0.08, "erodibility": 6.0, "cliff": (30.0, 36.0), "stone": "shale", "color": (0.11, 0.105, 0.1),
              "production": 2.0, "sources": ("stock1999", "selby1980", "kokaly2017", "gsa1991")},
}

NAMES = tuple(LITHOLOGIES)

SAND_COLOR = ((0.42, 0.33, 0.21), ("kokaly2017",))
TILL_COLOR = ((0.2, 0.19, 0.17), ("kokaly2017",))

TALUS_REPOSE = (34.0, 38.0, ("carson1977",))
