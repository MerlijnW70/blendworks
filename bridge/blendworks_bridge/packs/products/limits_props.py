"""Limits of the prop families."""
from ...core.limit_base import PHYSICAL, limit

PROP_DIMENSION = limit("prop_dimension", 100.0, "", PHYSICAL,
                       "Prop dimensions are metres, degrees, litres or kilograms; none of the families reaches 100 of its unit.")
