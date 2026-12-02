"""Limits of the meadow fields."""
from ...core.limit_base import MEMORY, PHYSICAL, TIME, limit

MOST_RESPONSES = limit("field_responses", 16, "responses", TIME,
                       "Each response is evaluated at every candidate of its population; sixteen cover every field and effect.")
TALLEST_RESPONSE = limit("response_factor", 4.0, "", PHYSICAL,
                         "A height response past fourfold turns a lawn grass into a reed; another element fits better.")
ELLENBERG_LOWEST = limit("ellenberg_moisture_min", 1.0, "", PHYSICAL, "Ellenberg's moisture scale starts at 1, extreme dryness.")
ELLENBERG_HIGHEST = limit("ellenberg_moisture", 12.0, "", PHYSICAL, "Ellenberg's moisture scale ends at 12, plants under water.")
MOST_PATH_POINTS = limit("meadow_path_points", 64, "points", TIME,
                         "Each point costs one least-time search over the path grid; 64 make a dense network.")

MAX_COVER_BUDGET = limit("cover_budget", 100_000_000, "instances", MEMORY,
                         "The instance budget the ground_cover schema accepts on every machine, so the published schema is the same everywhere; "
                         "cover_instances is what this machine can hold, checked when the call runs.")
FIRST_DAY = limit("first_day_of_year", 1.0, "day", PHYSICAL, "The first day of a year: day-of-year windows such as flowering start at 1 January.")
LAST_DAY = limit("last_day_of_year", 366.0, "day", PHYSICAL, "The last day of a leap year: a day-of-year window ends by 31 December.")
