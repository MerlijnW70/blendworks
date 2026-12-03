import re

from ...core.errors import bad_args
from ...core.schema import string
from ..materials.timber_species import SPECIES
from .limits_wood import SPECIES_TEXT

ROLES = ("seat", "leg", "stretcher", "medial", "rung", "spindle", "short", "slat", "bow", "arm", "stump", "rail", "back", "splat", "crest", "top", "apron", "post",
         "front", "low", "ring", "inner", "warp", "stile", "foot", "plank", "board", "trestle", "cleat", "rocker", "wedge", "peg")
EVERY = "all"
COMPANIONS = ("wedge", "peg")
SPECIES_HELP = ("Species instead of the traditional mix: one species for every part (maple), or role=species pairs for the parts whose names carry the role "
                "(seat=elm,leg=ash,bow=ash); a role beats a bare species, and wedges and pegs keep the species their joint chose unless named (wedge=maple). Roles: " + ", ".join(ROLES) + ".")


def species_schema():
    return string(SPECIES_HELP + " Species: " + ", ".join(SPECIES) + ".", max_length=SPECIES_TEXT)


def chosen_species(text):
    if not text:
        return {}
    chosen = {}
    for item in text.split(","):
        role, _, name = item.strip().rpartition("=")
        role = role.strip() or EVERY
        name = name.strip()
        if name not in SPECIES:
            raise bad_args(f"species {name!r} is not one of {', '.join(SPECIES)}")
        if role != EVERY and role not in ROLES:
            raise bad_args(f"part role {role!r} is not one of {', '.join(ROLES)}")
        chosen[role] = name
    return chosen


def role_of(name):
    tokens = [token for token in re.split(r"[_\W]+", name.lower()) if token in ROLES]
    companions = [token for token in tokens if token in COMPANIONS]
    return companions[-1] if companions else (tokens[0] if tokens else None)


def left_on_recipe_species(names, chosen):
    if not chosen or EVERY in chosen:
        return []
    return sorted(name for name in names if role_of(name) not in chosen)


def species_for(name, chosen):
    if not chosen:
        return None
    role = role_of(name)
    if role is not None and role in chosen:
        return chosen[role]
    if role in COMPANIONS:
        return None
    return chosen.get(EVERY)
