from ...core import hooks, host_slots
from ...core.policy import NO_SNAPSHOT, REPLACES_FILE, UNDO
from ...core.transaction import Transaction
from .receipts import CHECK, RECORD, Ledger, taken_guards
from .refusals import detail

RECORDED_COMMANDS = ("import", "run_python", "recalc_normals")
SCENE_INFO = "scene_info"


class Session:
    def __init__(self):
        self.ledger = Ledger()
        self.before = None
        self.dry = False
        self.receipt = None


SESSION = Session()


def watched(command):
    return command.mutates and command.snapshot != NO_SNAPSHOT


def law_mode(command):
    return RECORD if command.name in RECORDED_COMMANDS or command.snapshot == REPLACES_FILE else CHECK


def dry_answer(result):
    receipt = SESSION.receipt or {}
    SESSION.receipt = None
    answer = {"dry": True, "would": result, "would_fingerprint": receipt.get("fingerprint"), "would_change": receipt.get("changed", [])}
    if "laws" in receipt:
        answer["would_warn"] = receipt["laws"]
    return answer


def dry_run(handler, command, args):
    cleaned = handler.cleaned(command, args)
    if command.snapshot != UNDO or not command.mutates:
        return {"dry": True, "checked": "arguments", "note": f"{command.name} cannot be rolled back, so a dry call only checks its arguments; nothing changed"}
    outer = Transaction(f"dry {command.name}", handler.desktop).begin()
    SESSION.dry = True
    try:
        with host_slots.machine_slot(handler.queue):
            result = handler.execute(command, cleaned)
    finally:
        SESSION.dry = False
        outer.rollback()
    return dry_answer(result)


def guarded(handler, command, args):
    SESSION.receipt = None
    args, guards = taken_guards(args)
    SESSION.ledger.guard(guards.expect)
    if guards.dry:
        return args, dry_run(handler, command, args)
    return args, None


def before_command(command):
    SESSION.before = SESSION.ledger.before() if watched(command) else None


def after_command(command, result, context):
    if command.name == SCENE_INFO and isinstance(result, dict):
        result["fingerprint"] = SESSION.ledger.fingerprint()
    if SESSION.before is None or not isinstance(result, dict):
        return
    after = SESSION.ledger.current()
    entries, receipt = SESSION.ledger.settle(command.name, law_mode(command), SESSION.before, after)
    SESSION.before = None
    if not SESSION.dry:
        SESSION.ledger.commit(entries, after)
    SESSION.receipt = receipt


def reply_extras():
    receipt, SESSION.receipt = SESSION.receipt, None
    return {"receipt": receipt} if receipt is not None else {}


hooks.CALL_GUARDS.add(10, guarded)
hooks.ERROR_DETAIL.add(10, detail)
hooks.BEFORE_COMMAND.add(90, before_command)
hooks.AFTER_COMMAND.add(90, after_command)
hooks.REPLY_EXTRAS.add(10, reply_extras)
