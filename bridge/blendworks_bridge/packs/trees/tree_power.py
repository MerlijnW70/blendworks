"""Powers built from IEEE additions, multiplications and divisions only, so every host gets the same bits where the C library's pow differs in the last place."""

import math

LN2_HIGH = 6.93147180369123816490e-01
LN2_LOW = 1.90821492927058770002e-10
LN2 = LN2_HIGH + LN2_LOW
HALF_SQRT2 = 0.7071067811865476
LOG_TERMS = 12
EXP_TERMS = 18


def log(value):
    mantissa, exponent = math.frexp(value)
    if mantissa < HALF_SQRT2:
        mantissa *= 2.0
        exponent -= 1
    ratio = (mantissa - 1.0) / (mantissa + 1.0)
    square = ratio * ratio
    total = 0.0
    for term in range(LOG_TERMS - 1, -1, -1):
        total = total * square + 1.0 / (2 * term + 1)
    return 2.0 * ratio * total + exponent * LN2_HIGH + exponent * LN2_LOW


def exp(value):
    whole = round(value / LN2)
    rest = (value - whole * LN2_HIGH) - whole * LN2_LOW
    total = 1.0
    for term in range(EXP_TERMS, 0, -1):
        total = 1.0 + total * rest / term
    return math.ldexp(total, whole)


def power(base, exponent):
    if base == 0.0:
        return 0.0
    if exponent == 2.0:
        return base * base
    if exponent == 0.5:
        return math.sqrt(base)
    return exp(exponent * log(base))
