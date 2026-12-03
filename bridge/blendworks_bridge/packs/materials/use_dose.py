import math

HAND_SOILING_YEARS = 8.0
LACQUER_WEAR_YEARS = 8.0
PHOTO_YEARS = 3.0


def saturating(dose, scale):
    return 1.0 - math.exp(-max(dose, 0.0) / scale)
