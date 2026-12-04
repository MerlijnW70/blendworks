import json

from ...core.errors import bad_args
from ...core.limits import PATH_LENGTH
from ...core.schema import array, obj, string
from .limits_cad import MEASUREMENT_NAME_CHARACTERS, MOST_MEASUREMENTS

MEASUREMENT = obj({
    "name": string("Name the CAD code uses: measured.outline(name), measured.revolved(name) and the like.", max_length=MEASUREMENT_NAME_CHARACTERS),
    "record": string("The record path measure_part returned (measure/<photo>_<kind>.json).", max_length=PATH_LENGTH),
}, ["name", "record"])
MEASUREMENTS = array(MEASUREMENT, "Photo measurements the CAD code reads as ready-made profiles in metres, through the global measured: "
                     "outline(name, plane='XZ', smooth=False, above=None, below=None) a closed wire, cut to a band of heights when given, extruded(name, depth, ...) a solid centred on the plane, profile(name) and revolved(name) "
                     "about Z from stations, sections(name, squareness=2) and lofted(name) from width and depth per height, path(name) a centre line for sweeps and swept(name, radius) a round bar along it, "
                     "assume(quantity, metres, low, high, reason) returns and records a size the photographs do not give, with its plausible range (flagged when outside it), extents(name, heights) the [left, right] of the outline at each height (None above or below it), data(name) the result measure_part returned for that record, one shape for every kind: its fields at the top level (outline, stations, lathe, sweep, extrude_outline and the like, as that kind gives them) with kind naming the kind; a name not given or a field it does not hold is refused, naming what there is.", 0, MOST_MEASUREMENTS)


RECORD_FORMAT = "blendworks-measure-1"


def read_record(workspace, path):
    resolved = workspace.existing(path, (".json",))
    try:
        with open(resolved, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError) as error:
        raise bad_args(f"{path} is not a readable measurement record: {error}") from error
    if not isinstance(record, dict) or record.get("format") != RECORD_FORMAT or not isinstance(record.get("result"), dict):
        raise bad_args(f"{path} is not a measurement record; give the record path that measure_part returned")
    return record


def measurement_data(workspace, entries):
    out = {}
    for entry in entries or []:
        if entry["name"] in out:
            raise bad_args(f"two measurements are named {entry['name']!r}; give each its own name")
        record = read_record(workspace, entry["record"])
        out[entry["name"]] = {"kind": record["kind"], "result": record["result"], "record": entry["record"]}
    return out
