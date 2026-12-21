import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { checkBoundaries } from "../../scripts/lib/boundaries.js";
import { repoRoot } from "../../scripts/lib/paths.js";

function runPython(script: string): string {
  const prelude = `import sys, types
from types import SimpleNamespace
bpy = types.ModuleType("bpy")
bpy.context = SimpleNamespace(scene=SimpleNamespace(objects=[1, 2]), view_layer=SimpleNamespace(update=lambda: None))
sys.modules["bpy"] = bpy
sys.modules.setdefault("numpy", types.ModuleType("numpy"))
`;
  return execFileSync("python", ["-c", `${prelude}${script}`], { cwd: repoRoot, env: { ...process.env, PYTHONPATH: join(repoRoot, "bridge") }, encoding: "utf8" });
}

describe("core line budget for schema.py and autosave.py", () => {
  it("keeps schema.py <= 330 lines, autosave.py <= 355 lines, and total core <= 8565 lines", () => {
    const schemaLines = readFileSync(join(repoRoot, "bridge/blendworks_bridge/core/schema.py"), "utf8").replace(/\r\n/g, "\n").split("\n").length;
    const autosaveLines = readFileSync(join(repoRoot, "bridge/blendworks_bridge/core/autosave.py"), "utf8").replace(/\r\n/g, "\n").split("\n").length;
    expect(schemaLines).toBeLessThanOrEqual(330);
    expect(autosaveLines).toBeLessThanOrEqual(355);
    const check = checkBoundaries();
    expect(check.problems).toEqual([]);
    expect(check.size.modules).toBe(61);
    expect(check.size.lines).toBeLessThanOrEqual(8565);
  });
});

describe("core/schema.py builders and validators", () => {
  it("builds schemas, tags limits, identifies domain bounds, and validates values with exact errors", () => {
    const output = runPython(`
from blendworks_bridge.core import limits, schema
from blendworks_bridge.core.errors import BridgeError

assert schema.number("n") == {"type": "number", "description": "n"}
assert schema.number("n", 0, 10, 0, -1) == {"type": "number", "description": "n", "minimum": 0, "exclusiveMinimum": -1, "maximum": 10, "default": 0}
assert schema.length("len", default=2.0) == {"type": "number", "description": "len", "exclusiveMinimum": 0, "maximum": limits.MAX_LENGTH, "default": 2.0}
assert schema.integer("i", 1, 5, 1) == {"type": "integer", "description": "i", "minimum": 1, "maximum": 5, "default": 1}
assert schema.string("s", default="ok", max_length=12) == {"type": "string", "description": "s", "minLength": 1, "maxLength": 12, "default": "ok"}
assert schema.string("e", enum=("a", "b"), default="a") == {"type": "string", "description": "e", "enum": ["a", "b"], "default": "a"}
assert schema.boolean("b") == {"type": "boolean", "description": "b"}
assert schema.boolean("b", default=False) == {"type": "boolean", "description": "b", "default": False}
assert schema.array({"type": "integer"}, "a", 1, 3, [1]) == {"type": "array", "description": "a", "items": {"type": "integer"}, "minItems": 1, "maxItems": 3, "default": [1]}
v3 = schema.vector3("pos", default=[0, 0, 0])
assert v3["minItems"] == 3 and v3["maxItems"] == 3 and v3["default"] == [0, 0, 0]
assert v3["items"] == {"type": "number", "minimum": -limits.MAX_COORDINATE, "maximum": limits.MAX_COORDINATE}
assert schema.color("c", allow_alpha=True)["maxItems"] == 4 and schema.color("c", allow_alpha=False)["maxItems"] == 3
assert schema.names("ns", 2, 5)["items"] == {"type": "string", "minLength": 1, "maxLength": limits.NAME_LENGTH}
assert schema.point2()["description"] == "Point [x, y] in metres." and schema.point2()["minItems"] == 2
assert schema.point3("p")["description"] == "p" and schema.point3()["maxItems"] == 3
assert schema.points2("ps", 2, 4)["items"]["maxItems"] == 2 and schema.points3("ps", 1, 3)["items"]["maxItems"] == 3
assert schema.indices("idx")["items"] == {"type": "integer", "minimum": 0}
assert schema.described({"type": "boolean"}, "d") == {"type": "boolean", "description": "d"}

for sc, kw, expected in [
    ({"type": "number", "minimum": 0}, "minimum", True), ({"type": "number", "exclusiveMinimum": 0}, "exclusiveMinimum", True),
    ({"type": "number", "maximum": 0}, "maximum", True), ({"type": "number", "exclusiveMaximum": 0}, "exclusiveMaximum", True),
    ({"type": "number", "maximum": 5}, "maximum", False), ({"type": "integer", "minimum": 1}, "minimum", True),
    ({"type": "number", "minimum": 1}, "minimum", False), ({"type": "string", "minLength": 1}, "minLength", True),
    ({"type": "string", "minLength": 2}, "minLength", False), ({"type": "array", "minItems": 1, "maxItems": 10}, "minItems", True),
    ({"type": "array", "minItems": 2, "maxItems": 10}, "minItems", False), ({"type": "array", "minItems": 3, "maxItems": 4}, "maxItems", True),
    ({"type": "array", "maxItems": 5}, "maxItems", False),
    ({"type": "array", "maxItems": 5, "items": {"type": "string", "enum": ["a", "b", "c", "d", "e"]}}, "maxItems", True),
    ({"type": "array", "maxItems": 6, "items": {"type": "string", "enum": ["a", "b", "c", "d", "e"]}}, "maxItems", False),
]:
    assert schema.domain_bound(sc, kw) is expected, (sc, kw)

try:
    schema.obj({"a": schema.boolean("a")}, required=["missing"])
    raise AssertionError("expected ValueError")
except ValueError as err:
    assert "missing" in str(err)

s = schema.obj({
    "flag": schema.boolean("flag", default=False), "count": schema.integer("count", minimum=1, maximum=10),
    "size": schema.length("size", default=1.0), "ratio": schema.number("ratio", minimum=0.0, maximum=1.0),
    "mode": schema.string("mode", enum=["fast", "slow"], default="fast"),
    "label": schema.ref(schema.string("label"), "object", schema.EXISTS),
    "items": schema.names("items", min_items=1, max_items=limits.MAX_NAMES),
}, required=["count"])
assert s["additionalProperties"] is False and s["required"] == ["count"]
assert s["properties"]["size"][schema.LIMIT_TAGS]["maximum"] == "length" and type(s["properties"]["size"]["maximum"]) is float
assert s["properties"]["label"][schema.REF] == {"kind": "object", "use": "exists"} and any(b[3] == "length" for b in schema.bounds(s))

cleaned = schema.validate(s, {"count": 3.0, "ratio": 1})
assert cleaned == {"flag": False, "count": 3, "size": 1.0, "ratio": 1.0, "mode": "fast"} and type(cleaned["count"]) is int and type(cleaned["ratio"]) is float

_, probs = schema.check(s, {"flag": "yes", "count": 2.5, "size": 0, "ratio": float("inf"), "mode": "bad", "label": "", "items": [], "coun": 1})
msgs = [p["message"] for p in probs]
for needle in ("must be true or false", "must be a whole number", "must be greater than 0", "must be finite", "must be one of: fast, slow", "must not be empty", "needs at least 1 item(s); got 0", "did you mean count?"):
    assert any(needle in m for m in msgs), needle

_, probs2 = schema.check(s, {"count": 0, "size": 2_000_000.0, "ratio": -1, "items": ["a"] * 1001, "label": "x" * 256})
msgs2 = [p["message"] for p in probs2]
for needle in ("must be at least 1; got 0", "(limit length:", "must be at least 0.0; got -1.0", "Use instead:", "is longer than 255 characters"):
    assert any(needle in m for m in msgs2), needle

_, probs3 = schema.check(s, {"count": True, "items": "not-a-list", "label": "a\\x00b"})
msgs3 = [p["message"] for p in probs3]
for needle in ("must be a number", "must be an array", "contains a NUL character"):
    assert any(needle in m for m in msgs3), needle

try:
    schema.check({"type": "bogus"}, 1)
    raise AssertionError("expected ValueError")
except ValueError as err:
    assert "unknown schema type bogus" in str(err)

try:
    schema.validate(s, {})
    raise AssertionError("expected BridgeError")
except BridgeError as err:
    assert len(err.problems) == 1 and "is required" in err.problems[0]["message"]
print("ok")
`);
    expect(output.trim()).toBe("ok");
  });
});

describe("core/autosave.py pure helpers and Autosave lifecycle", () => {
  it("tests interval_from_environment, now_text, journaled, unreplayable, plural, and Autosave methods", () => {
    const output = runPython(`
import io, os, re, tempfile
from blendworks_bridge.core import autosave, limits, policy

assert autosave.interval_from_environment({}) == limits.DEFAULT_AUTOSAVE_SECONDS
assert autosave.interval_from_environment({autosave.ENVIRONMENT: "  OFF "}) is None
assert autosave.interval_from_environment({autosave.ENVIRONMENT: "12.5"}) == 12.5
assert autosave.interval_from_environment({autosave.ENVIRONMENT: "0"}) == 0.0
for bad in ("-1", "inf", "nan", "abc"):
    err, old = io.StringIO(), sys.stderr
    sys.stderr = err
    try:
        assert autosave.interval_from_environment({autosave.ENVIRONMENT: bad}) == limits.DEFAULT_AUTOSAVE_SECONDS
    finally:
        sys.stderr = old
    assert autosave.ENVIRONMENT in err.getvalue()

assert re.match(r"^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}Z$", autosave.now_text())
cmd_mut = SimpleNamespace(name="add", mutates=True, snapshot=policy.UNDO, policy=SimpleNamespace(writes_files=False))
cmd_ro = SimpleNamespace(name="info", mutates=False, snapshot=policy.NO_SNAPSHOT, policy=SimpleNamespace(writes_files=False))
cmd_py = SimpleNamespace(name="run_python", mutates=True, snapshot=policy.UNDO, policy=SimpleNamespace(writes_files=False))
cmd_rep = SimpleNamespace(name="load", mutates=True, snapshot=policy.REPLACES_FILE, policy=SimpleNamespace(writes_files=False))
cmd_wr = SimpleNamespace(name="exp", mutates=True, snapshot=policy.UNDO, policy=SimpleNamespace(writes_files=True))
assert autosave.journaled(cmd_mut) is True and autosave.journaled(cmd_ro) is False
assert autosave.unreplayable(cmd_mut) is None
assert autosave.unreplayable(cmd_py) == "run_python runs code that cannot be replayed"
assert autosave.unreplayable(cmd_rep) == "load replaces the whole scene from a file"
assert autosave.unreplayable(cmd_wr) == "replaying exp would write workspace files again"
assert autosave.plural(0, "item") == "0 items" and autosave.plural(1, "item") == "1 item" and autosave.plural(2, "item") == "2 items"

with tempfile.TemporaryDirectory() as root:
    ws = SimpleNamespace(root=root, relative=lambda p: os.path.relpath(p, root).replace("\\\\", "/"))
    off = autosave.Autosave(ws, None)
    assert off.enabled is False and off.status() == {"enabled": False}
    off.before(cmd_mut)
    off.after(cmd_mut, {}, [], 0.1)
    assert off.saves == 0 and off.seconds == 0.0

    folder = os.path.join(root, autosave.FOLDER)
    os.makedirs(folder, exist_ok=True)
    stale, legacy = os.path.join(folder, "autosave-99.blend"), os.path.join(folder, autosave.LEGACY)
    open(stale, "wb").close()
    open(legacy, "wb").close()
    svc = autosave.Autosave(ws, 0.0, idle_seconds=0.0)
    assert svc.enabled is True and not os.path.exists(stale) and os.path.exists(legacy)
    assert svc.snapshot_path(None) is None and svc.snapshot_path({}) is None and svc.snapshot_path({"snapshot": "a.blend"}) == os.path.join(folder, "a.blend")

    orig_write = autosave.write_snapshot
    def fake_write(target):
        with open(target, "wb") as h:
            h.write(b"BLENDER")
        return ["u1"], ["img1"]
    autosave.write_snapshot = fake_write
    try:
        svc.before(cmd_ro)
        assert svc.saves == 0
        svc.before(cmd_mut)
        assert svc.saves == 1 and svc.seconds >= 0.0 and svc.record["generation"] == 1 and svc.record["objects"] == 2
        assert svc.record["unused"] == ["u1"] and svc.record["unsaved_images"] == ["img1"] and svc.record["bytes"] == 7 and svc.idle_failed is None and svc.error is None
        svc.after(cmd_mut, {"x": 1}, [], 0.25)
        assert svc.entries == 1 and svc.replay_seconds == 0.25
        st = svc.status()
        assert st["enabled"] is True and st["journal"]["requests"] == 1 and st["spent"]["snapshots"] == 1 and st["last"]["generation"] == 1
        assert svc.idle() is True and svc.saves == 2 and svc.entries == 0 and svc.idle() is False
        svc.after(cmd_mut, {"x": 2}, [], 0.1)
        autosave.write_snapshot = lambda target: (_ for _ in ()).throw(OSError("disk full"))
        assert svc.idle() is False and svc.idle_failed is not None and "disk full" in svc.status()["error"]
        rec = svc.recovered(svc.record, svc.snapshot_path(svc.record), [{"cmd": "add", "seconds": 0.5}], [], None, None)
        assert rec["restored"] is True and rec["objects"] == 2 and rec["replayed"] == {"requests": 1, "seconds": 0.5} and rec["snapshot"]["generation"] == 2 and rec["unsaved_images"] == ["img1"]
    finally:
        autosave.write_snapshot = orig_write
print("ok")
`);
    expect(output.trim()).toBe("ok");
  });
});
