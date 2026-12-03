import math

import numpy

ELEMENTARY_SOURCE = "numpy 2 dispatches float64 exp, power and arctan2 to AVX-512 routines on x86-64 Linux that differ from the C library by an ulp; the native kernel calls the C library, so the python blow calls it too and both engines step the same numbers on every platform"


def elementwise(function, *arrays):
    shaped = numpy.broadcast_arrays(*(numpy.asarray(array, dtype=float) for array in arrays))
    flat = [array.ravel() for array in shaped]
    values = numpy.fromiter(map(guarded(function), *flat), dtype=float, count=flat[0].size)
    return values.reshape(shaped[0].shape)[()]


def guarded(function):
    def call(*arguments):
        try:
            return function(*arguments)
        except OverflowError:
            return math.inf
    return call


def exp(values):
    return elementwise(math.exp, values)


def power(base, exponent):
    return elementwise(math.pow, base, exponent)


def arctan2(y, x):
    return elementwise(math.atan2, y, x)
