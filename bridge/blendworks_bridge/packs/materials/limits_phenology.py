from ...core.limit_base import PHYSICAL, limit

NORMAL_MONTHS = limit("normal_months", 12, "months", PHYSICAL, "Climate normals give one mean per calendar month, January to December.")
LOWEST_MONTHLY_MEAN = limit("lowest_monthly_mean", -60.0, "C", PHYSICAL, "The coldest monthly mean on Earth, on the East Antarctic plateau, is about -57 C.")
HIGHEST_MONTHLY_MEAN = limit("highest_monthly_mean", 45.0, "C", PHYSICAL, "The hottest monthly means on Earth, in Death Valley and the Lut desert, stay below 40 C.")
