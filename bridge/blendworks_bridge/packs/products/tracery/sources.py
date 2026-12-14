FOIL_SOURCE = ("foils struck from centres on the half radius, so each foil circle touches the bounding circle and passes through its centre; "
               "the cusps stand where neighbouring foils cross (Bond, Gothic Architecture in England, 1905, ch. on tracery)")
WHEEL_CENTRE = {"value": 0.36, "source": "the centre foil of a wheel takes about a third of its radius, the mouchettes the ring around it (Bond 1905, curvilinear tracery)"}
WHEEL_REACH = {"value": 1.8, "source": ("mouchettes of a wheel are struck from equal circles turned round the centre, neighbouring circles crossing at the centre ring "
                                          "and beyond the rim, so every light curves the same way (Bond 1905, flowing tracery)")}
ROSE_CENTRE = {"value": 0.3, "source": "a rose keeps a foiled eye of about a third of its radius, the lights radiating from it (Bond 1905, rose windows)"}
LIGHT_SHARE = {"value": 0.5, "source": "radiating lights fill about half the pitch at their heads, the spandrels between them the rest (Bond 1905, rose windows)"}
MOUCHETTE_FLANK = {"value": 3.0, "source": "the convex flank of a mouchette is struck from about three head radii, or less where the spandrel is wide, its concave flank follows the neighbouring light (Bond 1905)"}
FLANK_STEP = 0.25
BAR_SHARE = {"value": 0.06, "source": "tracery bars about a sixteenth of the circle's radius in fretwork panels (Pye, Woodcarving: Tools, Materials and Equipment, 2002)"}
SHORT_GRAIN = {"value": 3.0, "source": ("a bar running across the grain narrower than about three times its thickness has short grain and snaps along the fibres "
                                         "(Pye 2002; Hoadley, Understanding Wood, 2000)")}
CHAMFER = {"value": 0.002, "source": "the arrises of pierced work are taken off with a chisel at 45 degrees, about 2 mm (Pye 2002, finishing fretwork)"}
LAND = {"value": 0.001, "source": "a chamfered or moulded bar keeps at least a millimetre of flat face between its arrises (Pye 2002)"}
QUIRK = {"value": 0.25, "source": "a Gothic bar moulding leaves a raised fillet on the face, a quirk of about a quarter of the hollow above the hollow chamfer (Bond 1905, mouldings)"}
CUSP = {"value": 0.0015, "source": "cusp points of carved tracery are left about 1-2 mm round so they do not crumble (Pye 2002)"}
EDGE_SOURCES = {
    "square": "sawn square through the board with a fret or coping saw and cleaned to the line (Pye 2002, piercing)",
    "chamfer": "both arrises chamfered at 45 degrees with a chisel, the chamfers mitred at the cusps (Pye 2002)",
    "moulded": "front arris cut to a hollow chamfer below a raised fillet, a Gothic bar moulding (Bond 1905, mouldings)",
}
PATTERN_SOURCES = {
    "trefoil": FOIL_SOURCE,
    "quatrefoil": FOIL_SOURCE,
    "cinquefoil": FOIL_SOURCE,
    "wheel": WHEEL_REACH["source"],
    "rose": ROSE_CENTRE["source"] + "; " + LIGHT_SHARE["source"] + "; " + MOUCHETTE_FLANK["source"],
    "outline": "an outline drawn on the face, bored and sawn through (Pye 2002, piercing)",
}
