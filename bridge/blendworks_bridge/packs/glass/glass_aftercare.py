import math

from .glass_heat import log_viscosity

SHEAR_MODULUS = 30e9
STRAIN_LOG_VISCOSITY = 13.5
SLUMP_LOG_VISCOSITY = 11.0
STRESS_FREE = 0.05
FINISHES = ("fire_polish", "acid_polish", "acid_etch", "sandblast")
SETTINGS = ("display", "table", "burial")
FROST = {"acid_etch": 0.22, "sandblast": 0.55}
WEATHERING_DIFFUSIVITY = 1e-23
LAMELLA_NM = 450.0
ANNEALING_LOG_VISCOSITY = 12.0
AFTERCARE_SOURCES = {
    "anneal": "Maxwell relaxation: frozen-in stress decays as exp(-t / tau), tau = eta(T) / G with G about 30 GPa for silicate glass; the soak must sit between the strain point (10^13.5 Pa s) and where the piece slumps (about 10^11 Pa s)",
    "frost": "estimate: acid-etched satin glass has a surface roughness Ra of about 0.5-1.5 um and sandblasted glass 2-6 um; as microfacet roughness 0.22 and 0.55",
    "wear": "estimate: a piece used on a table slides on its foot ring; abrasion roughens the resting ring by contact dose, about a tenth of the way to sandblasted per year of daily use, saturating",
    "dust": "estimate: dust settles on upward faces in proportion to their upward cosine; an undisturbed shelf covers about half its area in a year",
    "exposure": "process: a vessel lies on its side in the soil; seeping water wets the faces turned up to it longest, so leaching (and the film) is thickest there and thins to none on the sheltered side; the spread of thicknesses gives the spread of interference colours",
    "lamellae": "weathered Roman glass shows a stack of hydrated silica lamellae a few hundred nanometres thick each (estimate 450 nm); light interferes in the outermost, partly grown lamella, so the colour follows the total depth modulo one lamella",
    "annealing_point": "definition (ASTM C336): the annealing point is where viscosity is 10^12 Pa s; a lehr soak defaults to it",
    "weathering": "estimate: buried soda-lime glass leaches alkali into a hydrated silica layer growing as sqrt(D t), D about 1e-23 m2/s in damp soil; a layer of 0.1-1 um interferes as iridescence",
}


def relaxation_time(glass, temperature):
    return 10.0 ** float(log_viscosity(glass, temperature)) / SHEAR_MODULUS


def annealed(piece, temperature, hours):
    log_eta = float(log_viscosity(piece["glass"], temperature))
    if log_eta < SLUMP_LOG_VISCOSITY:
        raise ValueError(f"at {temperature} C the glass is at 10^{log_eta:.1f} Pa s and slumps in the lehr; soak near its annealing point {annealing_point(piece['glass'])} C")
    if log_eta > STRAIN_LOG_VISCOSITY + 1.0:
        raise ValueError(f"at {temperature} C the glass is at 10^{log_eta:.1f} Pa s, below its strain point; stress cannot relax, soak near its annealing point {annealing_point(piece['glass'])} C")
    tau = relaxation_time(piece["glass"], temperature)
    residual = math.exp(-hours * 3600.0 / tau)
    piece["anneal"] = {"temperature": temperature, "hours": hours, "residual_stress": residual}
    piece["history"].append("anneal")
    return piece, {"relaxation_seconds": round(tau, 3), "residual_stress_share": round(residual, 6)}


def stress_free(piece):
    return piece.get("anneal", {}).get("residual_stress", 1.0) <= STRESS_FREE


def finished(piece, process, low, high):
    piece.setdefault("finishes", []).append({"process": process, "from": low, "to": high})
    if process == "fire_polish":
        piece.setdefault("rim", {})["finish"] = "fire_polished"
    if process in ("fire_polish", "acid_polish"):
        for cut in piece.get("cuts", []):
            cut["polish"] = "acid" if process == "acid_polish" else "wheel"
    piece["history"].append(process)
    return piece, {"process": process, "from": low, "to": high}


def aged(piece, years, setting, strength=1.0, coverage=0.7):
    piece["age"] = {"years": years, "setting": setting, "strength": strength, "coverage": coverage}
    piece["history"].append(f"age_{setting}")
    return piece, {"years": years, "setting": setting, "weathered_layer_nm": round(weathered_film_nm(piece["age"]), 1)}


def wear_roughness(years):
    return FROST["sandblast"] * (1.0 - math.exp(-0.1 * years))


def dust_cover(years):
    return 1.0 - math.exp(-math.log(2.0) * years)


def weathered_film_nm(age):
    if not age or age["setting"] != "burial":
        return 0.0
    return math.sqrt(WEATHERING_DIFFUSIVITY * age.get("strength", 1.0) * age["years"] * 3.156e7) * 1e9


def outer_lamella_nm(depth_nm):
    return depth_nm % LAMELLA_NM


def annealing_point(glass):
    low, high = 300.0, 900.0
    for _ in range(60):
        middle = (low + high) / 2.0
        if float(log_viscosity(glass, middle)) > ANNEALING_LOG_VISCOSITY:
            low = middle
        else:
            high = middle
    return round((low + high) / 2.0, 1)
