import re

from ...core.errors import BAD_ARGS, FAILED, FORBIDDEN, NOT_FOUND, BridgeError

ARGUMENT = "argument"
REFERENCE = "reference"
GEOMETRY = "geometry"
TOPOLOGY = "topology"
CONSTRAINT = "constraint"
STATE = "state"
FAMILIES = (ARGUMENT, REFERENCE, GEOMETRY, TOPOLOGY, CONSTRAINT, STATE)
FAMILY_OF_CODE = {BAD_ARGS: ARGUMENT, NOT_FOUND: REFERENCE, FAILED: STATE, FORBIDDEN: STATE}
CODE_OF_FAMILY = {ARGUMENT: BAD_ARGS, REFERENCE: NOT_FOUND, GEOMETRY: BAD_ARGS, TOPOLOGY: FAILED, CONSTRAINT: BAD_ARGS, STATE: FAILED}
DETAIL_FIELDS = ("code", "at", "got", "required", "hint")
NAMED_FIELD = re.compile(r"^(args(?:\.\w+|\[\d+\])+) ")
FAULT_HINT = "the scene was rolled back unchanged; this is a fault in the tool, not a rule you broke: try other arguments or another tool"


def refusal(family, message, at=None, got=None, required=None, hint=None):
    if family not in FAMILIES:
        raise ValueError(f"unknown error family {family}")
    error = BridgeError(CODE_OF_FAMILY[family], message)
    error.family, error.at, error.got, error.required, error.hint = family, at, got, required, hint
    return error


def from_problem(problem):
    limit = problem.get("limit")
    required = {key: limit[key] for key in ("keyword", "value", "name", "reason") if key in limit} if limit else problem["message"]
    return {"at": problem.get("argument"), "got": problem.get("value"), "required": required, "hint": problem.get("instead") or problem["message"]}


def from_fault(where, cause):
    fault = f"{type(cause).__name__}: {cause}"
    return {"at": where, "got": fault, "required": f"{where} finishes without an internal fault", "hint": FAULT_HINT}


def detail(error, where=None):
    family = getattr(error, "family", None) or FAMILY_OF_CODE.get(error.code, STATE)
    found = {"at": getattr(error, "at", None), "got": getattr(error, "got", None), "required": getattr(error, "required", None), "hint": getattr(error, "hint", None)}
    problems = getattr(error, "problems", None)
    cause = error.__cause__
    if found["at"] is None and problems:
        found = from_problem(problems[0])
    elif found["at"] is None and NAMED_FIELD.match(error.message):
        found["at"] = NAMED_FIELD.match(error.message).group(1)
    elif found["at"] is None and family == STATE and cause is not None and not isinstance(cause, BridgeError):
        found = from_fault(where, cause)
    return {"code": family, "at": found["at"] if found["at"] is not None else where, "got": found["got"], "required": found["required"],
            "hint": found["hint"] if found["hint"] is not None else error.message}
