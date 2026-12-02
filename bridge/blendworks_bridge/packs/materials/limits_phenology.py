from ...core.limit_base import PHYSICAL, limit

NORMAL_MONTHS = limit("normal_months", 12, "months", PHYSICAL, "Climate normals give one mean per calendar month, January to December.")
LOWEST_MONTHLY_MEAN = limit("lowest_monthly_mean", -60.0, "C", PHYSICAL, "The coldest monthly mean on Earth, on the East Antarctic plateau, is about -57 C.")
HIGHEST_MONTHLY_MEAN = limit("highest_monthly_mean", 45.0, "C", PHYSICAL, "The hottest monthly means on Earth, in Death Valley and the Lut desert, stay below 40 C.")
FEWEST_BLADE_VEINS = limit("fewest_blade_veins", 1.0, "veins", PHYSICAL, "A grass blade has at least its midrib.")
MOST_BLADE_VEINS = limit("most_blade_veins", 200.0, "veins", PHYSICAL, "Grass veins lie 0.2-0.4 mm apart (Christin et al. 2013), so the widest grass and sedge blades, about 6 cm, hold up to 200.")
