"""How an interior ages, from the processes that age it: dust settling between cleanings, hands and shoes soiling
what they touch, light fading what it falls on, and feet and furniture abrading lacquer and paint. Age runs from 0
(just handed over) through 0.35 (lived in, about nine years) to 1 (old and neglected, 25 years); each sign of use is a
dose over that time times a sensitivity, saturating as a surface's look stops changing. Where the dose falls (which
faces look up, which spots are touched, walked, sunlit) is the business of the masks that use these amounts."""

import math

LIVED_IN = 0.35
YEARS_AT_FULL_AGE = 25.0
DUST_RATE = 3.0
DUST_VISIBLE = 300.0
CLEANING_DAYS = (7.0, 365.0)
HAND_SOILING_YEARS = 8.0
LACQUER_WEAR_YEARS = 8.0
SCRATCH_YEARS = 10.0
PHOTO_YEARS = 3.0
YELLOWING_YEARS = 15.0
PAINT_CHIP_YEARS = 12.0
GLASS_CLEANING_DAYS = (14.0, 540.0)
GLASS_SOILING_DAYS = 120.0
SHRINKAGE_YEARS = 20.0
SETTLEMENT_YEARS = 6.0
REPAINT_YEARS = 8.0


def years(age):
    return YEARS_AT_FULL_AGE * min(max(age, 0.0), 1.0)


def saturating(dose, scale):
    """The visible share of a change whose dose is `dose` and whose look saturates over `scale` of it."""
    return 1.0 - math.exp(-max(dose, 0.0) / scale)


def days_since_cleaning(age, interval):
    """Undisturbed spots go longer between cleanings as a home ages and is kept less: from the routine interval of a
    new home to the longest of a neglected one, growing with the square of age."""
    shortest, longest = interval
    return shortest + (longest - shortest) * min(max(age, 0.0), 1.0) ** 2


def dust(age):
    """Settled dust on a horizontal surface: deposition of household dust at DUST_RATE mg/m2 a day (measured indoor
    rates run from about 1 to 10 mg/m2 a day; Edwards, Yurkow and Lioy 1998; Lioy et al. 2002) over the days since it
    was last wiped; a film of about DUST_VISIBLE mg/m2 reads plainly as dust."""
    mass = DUST_RATE * days_since_cleaning(age, CLEANING_DAYS)
    return saturating(mass, DUST_VISIBLE) if age > 0.0 else 0.0


def glazing(age):
    return saturating(days_since_cleaning(age, GLASS_CLEANING_DAYS), GLASS_SOILING_DAYS) if age > 0.0 else 0.0


SOURCES = {
    "dust": {"rate": DUST_RATE, "unit": "mg/m2 per day", "range": [1.0, 10.0],
             "source": "Edwards, Yurkow and Lioy 1998; Lioy et al. 2002: indoor settled dust deposition"},
    "dust_visible": {"value": DUST_VISIBLE, "unit": "mg/m2", "source": "stated: the load at which a film reads plainly as dust"},
    "traffic": {"value": LACQUER_WEAR_YEARS, "unit": "years", "source": "NWFA: residential floor finishes recoated every 3 to 5 years"},
    "sun_fade": {"value": PHOTO_YEARS, "unit": "years", "source": "Hon and Minemura 2001: wood colour changes mostly in its first years of light"},
    "grime": {"value": HAND_SOILING_YEARS, "unit": "years", "source": "stated"},
    "scratches": {"value": SCRATCH_YEARS, "unit": "years", "source": "stated"},
    "ghosts": {"value": YELLOWING_YEARS, "unit": "years", "source": "stated: paint yellowing"},
    "glazing_dirt": {"value": GLASS_SOILING_DAYS, "unit": "days", "source": "stated"},
    "cracks": {"value": SETTLEMENT_YEARS, "unit": "years", "source": "stated: shrinkage and settlement cracking shows within the first years"},
}

PROCESSES = {
    "dust": dust,
    "grime": lambda age: saturating(years(age), HAND_SOILING_YEARS),
    "traffic": lambda age: saturating(years(age), LACQUER_WEAR_YEARS),
    "scratches": lambda age: saturating(years(age), SCRATCH_YEARS),
    "sun_fade": lambda age: saturating(years(age), PHOTO_YEARS),
    "ghosts": lambda age: saturating(years(age), YELLOWING_YEARS),
    "paint_wear": lambda age: saturating(years(age), PAINT_CHIP_YEARS),
    "glazing_dirt": glazing,
    "board_gap": lambda age: min(1.0, years(age) / SHRINKAGE_YEARS),
    "board_lift": lambda age: min(1.0, years(age) / YEARS_AT_FULL_AGE) ** 2,
    "cracks": lambda age: saturating(years(age), SETTLEMENT_YEARS),
    "drips": lambda age: min(1.0, years(age) / REPAINT_YEARS / 3.0),
}
SIGNS = tuple(PROCESSES)
BOARD_GAP_GROWTH = 0.0012
BOARD_LIFT = 0.0015


def amount(sign, age):
    return PROCESSES[sign](age)


def cracks_per_corner(age):
    """Shrinkage and settlement cracks open in the first years and then stay: about one per corner in the first six
    years, up to three when the house has moved for decades."""
    return int(math.floor(3.0 * amount("cracks", age) + 0.4)) if age > 0.0 else 0


def report(age):
    return {"age": age, "years": round(years(age), 2), "sources": SOURCES, **{sign: round(amount(sign, age), 4) for sign in SIGNS},
            "cracks_per_corner": cracks_per_corner(age)}


def of(record, args):
    return args["age"] if args.get("age") is not None else (record or {}).get("age", LIVED_IN)
