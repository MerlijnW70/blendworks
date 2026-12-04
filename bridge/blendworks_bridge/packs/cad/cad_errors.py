from ..modelling.refusals import ARGUMENT, CONSTRAINT, GEOMETRY, STATE, refusal

HINTS = {
    "cad_syntax": (ARGUMENT, "fix the Python syntax at that line; the source must be a plain Python module that imports cadquery as cq"),
    "cad_exception": (GEOMETRY, "the CadQuery code failed at that line: check the dimensions (metres), that the faces you select exist and that fillets are smaller than the edges they round"),
    "cad_measurement": (ARGUMENT, "use measured.<call>(name) with a name given in measurements, and the call that fits its kind: outline or extruded for outlines, profile or revolved for stations, sections or lofted for sections, path for centre lines"),
    "cad_contract": (ARGUMENT, "define parts() -> {name: Workplane or Shape}, materials() -> {name: material} for every part and connections() -> [{a, b, kind}] with names from parts()"),
    "cad_path": (CONSTRAINT, "read and write only files inside the workspace, with paths relative to it"),
    "cad_network": (CONSTRAINT, "the model runs without a network: put every value in the code"),
    "cad_process": (CONSTRAINT, "the model may not start processes or load native libraries: use cadquery, math and numpy only"),
    "cad_memory": (CONSTRAINT, "the model used more memory than memory_mb allows: build fewer or simpler solids, or raise memory_mb"),
    "cad_timeout": (CONSTRAINT, "the model ran longer than time_limit: avoid loops of booleans over hundreds of solids, union fewer pieces, or raise time_limit"),
    "cad_too_big": (CONSTRAINT, "the model is larger than the scene limits: fewer parts or a coarser tolerance"),
    "cad_environment": (STATE, "install the CAD environment once with the setup command, then build again"),
    "cad_crash": (STATE, "the CAD process stopped without a result; simplify the operation at the end of the output and build again"),
}


def cad_error(code, message, line=None, got=None):
    family, hint = HINTS[code]
    at = f"source line {line}" if line is not None else "source"
    error = refusal(family, f"{code}: {message}", at=at, got=got if got is not None else message, required=code, hint=hint)
    error.cad_code = code
    error.line = line
    return error
