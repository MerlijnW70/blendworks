import bpy

from .refusals import ARGUMENT, STATE, refusal
from .fingerprint import object_digests, receipt, scene_fingerprint
from .laws import Entry, checked_entry, declared_form, inferred_form
from .mesh_laws import mesh_laws

MOST_WARNINGS = 20
CHECK = "check"
RECORD = "record"
REFORM = "reform"
DRY_FIELD = "dry"
EXPECT_FIELD = "expect"
GUARD_FIELDS = (DRY_FIELD, EXPECT_FIELD)


class Guards:
    def __init__(self, dry=False, expect=None):
        self.dry = dry
        self.expect = expect


def taken_guards(args):
    if not any(field in args for field in GUARD_FIELDS):
        return args, Guards()
    rest = {key: value for key, value in args.items() if key not in GUARD_FIELDS}
    dry, expect = args.get(DRY_FIELD, False), args.get(EXPECT_FIELD)
    if not isinstance(dry, bool):
        raise refusal(ARGUMENT, "dry must be true or false", at=DRY_FIELD, got=dry, required="true or false", hint="pass dry: true to check a call without changing the scene")
    if expect is not None and (not isinstance(expect, str) or not expect.startswith("0x")):
        raise refusal(ARGUMENT, "expect must be a scene fingerprint such as 0x1f2e3d4c5b6a7980", at=EXPECT_FIELD, got=expect,
                      required="a fingerprint from scene_info or a receipt", hint="pass the fingerprint scene_info or the last receipt returned")
    return rest, Guards(dry, expect)


def scene_objects():
    return list(bpy.context.scene.objects)


class Ledger:
    def __init__(self):
        self.entries = {}
        self.digests = None

    def current(self):
        bpy.context.view_layer.update()
        return object_digests(scene_objects())

    def fingerprint(self):
        return scene_fingerprint(self.current())

    def before(self):
        self.adopt(self.current())
        return self.digests

    def adopt(self, digests):
        known = self.entries
        self.entries = {}
        for obj in scene_objects():
            if obj.name not in digests or obj.type != "MESH":
                continue
            digest, geometry = digests[obj.name]
            entry = known.get(obj.name)
            if entry is not None and entry.geometry == geometry:
                self.entries[obj.name] = Entry(digest, geometry, entry.report, entry.form)
            else:
                report = mesh_laws(obj.data)
                self.entries[obj.name] = Entry(digest, geometry, report, declared_form(obj) or inferred_form(report))
        self.digests = digests

    def guard(self, expect, digests=None):
        if expect is None:
            return
        actual = scene_fingerprint(digests if digests is not None else self.current())
        if actual != expect:
            raise refusal(STATE, f"the scene changed since fingerprint {expect}; it is now {actual}", at=EXPECT_FIELD, got=actual, required=expect,
                          hint="call scene_info to see the scene as it is now, then call again with its fingerprint")

    def checked(self, command, mode, before, after):
        by_geometry = {entry.geometry: entry for entry in self.entries.values()}
        entries, warnings = {}, []
        for obj in scene_objects():
            if obj.name not in after or obj.type != "MESH":
                continue
            digest, geometry = after[obj.name]
            known = self.entries.get(obj.name)
            if known is not None and known.geometry == geometry and declared_form(obj) in (None, known.form):
                entries[obj.name] = Entry(digest, geometry, known.report, known.form)
            elif mode != RECORD and geometry in by_geometry and declared_form(obj) in (None, by_geometry[geometry].form):
                twin = by_geometry[geometry]
                entries[obj.name] = Entry(digest, geometry, twin.report, twin.form)
            elif mode == RECORD:
                report = mesh_laws(obj.data)
                entries[obj.name] = Entry(digest, geometry, report, declared_form(obj) or inferred_form(report))
            else:
                entries[obj.name], warning = checked_entry(command, obj, digest, geometry, known, mode == REFORM)
                if warning is not None:
                    warnings.append(warning)
        return entries, warnings

    def settle(self, command, mode, before, after):
        entries, warnings = self.checked(command, mode, before, after)
        entry = receipt(before, after)
        if warnings:
            entry["laws"] = warnings[:MOST_WARNINGS]
        return entries, entry

    def commit(self, entries, after):
        self.entries = entries
        self.digests = after
