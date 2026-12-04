from ..modelling.refusals import ARGUMENT, CONSTRAINT, GEOMETRY, STATE, refusal

HINTS = {
    "segment_environment": (STATE, "install the segmentation runtime and models once with the setup command (npm run segment:setup), then segment again"),
    "segment_model": (STATE, "the segmentation models failed on this photograph; check that it is a normal colour photograph, or run the setup command again to repair the environment"),
    "segment_network": (CONSTRAINT, "segmenting runs without a network; the models are local after the setup command"),
    "segment_timeout": (CONSTRAINT, "the models ran longer than time_limit: raise time_limit (the first run on a CPU is the slowest) or use a smaller photograph"),
    "segment_crash": (STATE, "the segmentation process stopped without a result; run the setup command again, then segment again"),
    "segment_empty": (GEOMETRY, "no object stands out from the background; give a box or points on the object"),
    "segment_hint": (ARGUMENT, "the box or points do not fall on an object the matte found; put the points inside the object and the box around it"),
}


def segment_error(code, message, got=None):
    family, hint = HINTS[code]
    error = refusal(family, f"{code}: {message}", at="photograph", got=got if got is not None else message, required=code, hint=hint)
    error.segment_code = code
    return error
