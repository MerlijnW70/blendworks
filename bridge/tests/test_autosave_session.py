import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import Bridge, run

from blendworks_bridge.core import Handler
from blendworks_bridge.core import autosave_session
from blendworks_bridge.core.autosave_session import OWNER, SESSION_VARIABLE, session_identity
from blendworks_bridge.core.errors import BridgeError


class Session(Bridge):
    def __init__(self, workspace, name, seconds=3600.0):
        self.handler = Handler(workspace, autosave_seconds=seconds, session=name)
        self.workspace = self.handler.workspace.root
        self.next_id = 0


def sessions_folder(workspace):
    return os.path.join(workspace, ".blendworks", "sessions")


def dead_pid():
    child = subprocess.Popen([sys.executable, "-I", "-c", "pass"])
    child.wait()
    return child.pid


def plant(workspace, name, pid, owner, files=("autosave-1.blend", "autosave.json")):
    folder = os.path.join(sessions_folder(workspace), name)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, OWNER), "w", encoding="utf-8") as handle:
        json.dump({"pid": pid, "owner": owner, "kind": "headless", "token": name}, handle)
    for file in files:
        with open(os.path.join(folder, file), "w", encoding="utf-8") as handle:
            handle.write("{}")
    return folder


def test_two_sessions_on_one_workspace_keep_their_own_autosaves(bridge):
    first = Session(bridge.workspace, "alpha")
    first.ok("add_primitive", type="cube", name="A")
    assert first.handler.autosave.snapshot("first")
    kept = sorted(os.listdir(first.handler.autosave.folder))
    second = Session(bridge.workspace, "beta")
    second.ok("add_primitive", type="cube", name="B", location=[3.0, 0.0, 0.0])
    assert second.handler.autosave.snapshot("second")
    assert second.handler.autosave.snapshot("again")
    assert first.handler.autosave.folder != second.handler.autosave.folder
    assert sorted(os.listdir(first.handler.autosave.folder)) == kept, "the second session touched the first one's autosave"
    restored = Session(bridge.workspace, "alpha").ok("recover")
    assert restored["restored"] is True and restored["path"].startswith(".blendworks/sessions/alpha/")
    assert sorted(obj.name for obj in bpy.context.scene.objects) == ["A"]


def test_stale_sessions_are_reclaimed_and_live_ones_kept(bridge):
    gone = dead_pid()
    ghost = plant(bridge.workspace, "ghost", gone, gone)
    alive = plant(bridge.workspace, "alive", gone, os.getpid())
    fresh = Session(bridge.workspace, "fresh")
    assert fresh.handler.session.reclaimed == ["ghost"]
    assert not os.path.exists(ghost) and os.path.isfile(os.path.join(alive, "autosave.json"))


def test_a_restarted_session_takes_over_its_own_folder(bridge):
    folder = plant(bridge.workspace, "phoenix", dead_pid(), os.getpid())
    session = Session(bridge.workspace, "phoenix")
    with open(os.path.join(folder, OWNER), encoding="utf-8") as handle:
        assert json.load(handle)["pid"] == os.getpid()
    assert os.path.isfile(os.path.join(folder, "autosave.json"))
    assert session.handler.autosave.folder == folder


def test_a_session_still_served_by_a_live_blender_is_refused(bridge):
    holder = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"])
    saved = autosave_session.TAKEOVER_SECONDS
    autosave_session.TAKEOVER_SECONDS = 0.3
    try:
        plant(bridge.workspace, "busy", holder.pid, holder.pid)
        try:
            Session(bridge.workspace, "busy")
        except BridgeError as error:
            assert f"still served by Blender process {holder.pid}" in error.message, error.message
        else:
            raise AssertionError("a second live session took over the first one's folder")
    finally:
        autosave_session.TAKEOVER_SECONDS = saved
        holder.kill()
        holder.wait()


def test_session_identity_comes_from_the_launcher(bridge):
    assert session_identity(True) == (f"d{os.getpid()}", os.getpid())
    assert session_identity(False, {}) == (f"p{os.getppid()}", os.getppid())
    assert session_identity(False, {SESSION_VARIABLE: "abc-1", "BLENDWORKS_SESSION_OWNER": "42"}) == ("abc-1", 42)
    for bad in ("../x", "a/b", "x" * 65):
        try:
            session_identity(False, {SESSION_VARIABLE: bad})
        except BridgeError as error:
            assert error.code == "bad_args"
        else:
            raise AssertionError(f"{bad!r} was accepted as a session id")


def test_the_desktop_session_leaves_nothing_behind(bridge):
    handler = Handler(bridge.workspace, desktop=True)
    folder = handler.session.folder
    assert os.path.isfile(os.path.join(folder, OWNER)) and handler.autosave.enabled is False
    handler.close()
    assert not os.path.exists(folder)


run(globals())
