import numpy

from ..materials.timber import (ABRASION_ATTRIBUTE, DUST_ATTRIBUTE, FINISH_AGE_ATTRIBUTE, GRIME_ATTRIBUTE, PATINA_ATTRIBUTE, PATINA_DEPTH_UM, SCUFF_ATTRIBUTE,
                                WEAR_ATTRIBUTE)
from ..materials.timber_finish import FINISHES, STAINS
from .wood_grain import carry_piece

REFINISH_SOURCE = ("refinishing strips or sands the old film and its stain, then lays the new finish on: the worn film, its scratches, the dust and the dirt "
                   "held in the film go with it, and the new film is unworn; dents, shrinkage and checks stay in the wood, dirt that soaked into bare worn spots "
                   "stays in the cells, the light-darkened wood stays, and spots worn through that darkened layer stay fresh-coloured (Flexner, Understanding "
                   "Wood Finishing, 2005, on stripping and refinishing; Hon and Minemura 2001 on the depth of light darkening)")
KEPT = ("dents", "shrinkage", "checks", "light patina in the wood", "fresh-coloured spots worn through the patina", "dirt soaked into bare worn spots")
REMOVED = ("wear through the old film", "scratches in the film", "dust", "dirt held in the old film", "the old film's oxidised colour")
FINISH_KEY = "finish"
STAIN_KEY = "stain"


def values_of(obj, name):
    attribute = obj.data.attributes.get(name)
    if attribute is None or attribute.domain != "POINT":
        return None
    values = numpy.empty(len(attribute.data), dtype=numpy.float32)
    attribute.data.foreach_get("value", values)
    return values.astype(float)


def write(obj, name, values):
    attribute = obj.data.attributes.get(name) or obj.data.attributes.new(name, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def lost(abrasion, depth_um):
    reach = max(depth_um, 1.0)
    t = numpy.clip((abrasion - reach * 0.6) / (reach * 0.8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def aged(obj):
    return values_of(obj, ABRASION_ATTRIBUTE) is not None or float(obj.get(FINISH_AGE_ATTRIBUTE, 0.0)) > 0.0


def refinish(obj, frame, finish, stain):
    before = (frame.get(FINISH_KEY), frame.get(STAIN_KEY, "none"))
    if before[0] not in FINISHES or not aged(obj) or before == (finish, stain):
        return None
    abrasion = values_of(obj, ABRASION_ATTRIBUTE)
    if abrasion is not None:
        film = FINISHES[before[0]]["film_um"] + STAINS[before[1]]["depth_um"]
        for name, values in ((GRIME_ATTRIBUTE, values_of(obj, GRIME_ATTRIBUTE)), (PATINA_ATTRIBUTE, values_of(obj, PATINA_ATTRIBUTE))):
            if values is None:
                continue
            kept = lost(abrasion, film) if name == GRIME_ATTRIBUTE else 1.0 - lost(abrasion, PATINA_DEPTH_UM)
            write(obj, name, values * kept)
        for name in (ABRASION_ATTRIBUTE, SCUFF_ATTRIBUTE, DUST_ATTRIBUTE, WEAR_ATTRIBUTE):
            if values_of(obj, name) is not None:
                write(obj, name, numpy.zeros(len(abrasion)))
    obj[FINISH_AGE_ATTRIBUTE] = 0.0
    carry_piece(obj)
    return {"from": {"finish": before[0], "stain": before[1]}, "kept": list(KEPT), "removed": list(REMOVED)}
