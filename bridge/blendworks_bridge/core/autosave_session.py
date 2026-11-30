"""Workspace sessions: each session's own autosave folder, held by an owner lock with a liveness check."""

import json
import os
import re
import shutil
import time
import uuid

from .errors import BridgeError
from .host_locks import process_alive

SESSIONS = "sessions"
OWNER = "owner.json"
SESSION_VARIABLE = "BLENDWORKS_SESSION"
OWNER_VARIABLE = "BLENDWORKS_SESSION_OWNER"
SESSION_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
TAKEOVER_SECONDS = 10.0
TAKEOVER_STEP_SECONDS = 0.1
UNREADABLE_GRACE_SECONDS = 5.0
ABANDONED_SECONDS = 60.0


def whole_number(text):
    text = (text or "").strip()
    return int(text) if text.isdigit() and int(text) > 0 else None


def session_identity(desktop, environ=None):
    environ = os.environ if environ is None else environ
    if desktop:
        return f"d{os.getpid()}", os.getpid()
    chosen = environ.get(SESSION_VARIABLE, "").strip()
    if chosen and not SESSION_PATTERN.match(chosen):
        raise BridgeError("bad_args", f"{SESSION_VARIABLE} must be 1 to 64 letters, digits, - or _, not {chosen!r}")
    owner = whole_number(environ.get(OWNER_VARIABLE)) or os.getppid()
    return chosen or f"p{owner}", owner


def read_owner(path):
    try:
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return "unreadable"
    if isinstance(record, dict) and isinstance(record.get("pid"), int) and isinstance(record.get("owner"), int):
        return record
    return "unreadable"


def age_seconds(path):
    try:
        return time.time() - os.stat(path).st_mtime
    except OSError:
        return 0.0


def session_alive(record):
    return process_alive(record["pid"]) or process_alive(record["owner"])


class WorkspaceSession:
    def __init__(self, state_folder, session_id, owner, kind):
        if not SESSION_PATTERN.match(session_id):
            raise ValueError(f"a session id is 1 to 64 letters, digits, - or _, not {session_id!r}")
        self.root = os.path.join(state_folder, SESSIONS)
        self.id = session_id
        self.folder = os.path.join(self.root, session_id)
        self.lock = os.path.join(self.folder, OWNER)
        self.record = {"pid": os.getpid(), "owner": int(owner), "kind": kind, "token": uuid.uuid4().hex, "since": int(time.time())}
        self.reclaimed = []

    def open(self):
        os.makedirs(self.folder, exist_ok=True)
        self.claim()
        self.reclaimed = self.reclaim_stale()
        return self

    def claim(self):
        deadline = time.monotonic() + TAKEOVER_SECONDS
        while True:
            if self.create():
                return
            current = read_owner(self.lock)
            if current is None:
                continue
            if current == "unreadable":
                if age_seconds(self.lock) > UNREADABLE_GRACE_SECONDS:
                    self.replace()
                    return
            elif current["pid"] == os.getpid() or not process_alive(current["pid"]):
                self.replace()
                return
            if time.monotonic() >= deadline:
                holder = current["pid"] if isinstance(current, dict) else "unknown"
                raise BridgeError("failed", f"the workspace session {self.id} is still served by Blender process {holder}; stop it, or start this session with another {SESSION_VARIABLE}")
            time.sleep(TAKEOVER_STEP_SECONDS)

    def create(self):
        try:
            descriptor = os.open(self.lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            return False
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(self.record))
        return True

    def replace(self):
        partial = f"{self.lock}.{self.record['token']}.partial"
        with open(partial, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(self.record))
        os.replace(partial, self.lock)

    def owned(self):
        current = read_owner(self.lock)
        return isinstance(current, dict) and current.get("token") == self.record["token"]

    def reclaim_stale(self):
        reclaimed = []
        try:
            names = sorted(os.listdir(self.root))
        except OSError:
            return reclaimed
        for name in names:
            folder = os.path.join(self.root, name)
            if name == self.id or not os.path.isdir(folder):
                continue
            lock = os.path.join(folder, OWNER)
            record = read_owner(lock)
            if isinstance(record, dict):
                stale = not session_alive(record)
            else:
                stale = age_seconds(lock if record is not None else folder) > ABANDONED_SECONDS
            if stale:
                shutil.rmtree(folder, ignore_errors=True)
                reclaimed.append(name)
        return reclaimed

    def close(self, remove_folder=False):
        if not self.owned():
            return
        if remove_folder:
            shutil.rmtree(self.folder, ignore_errors=True)
            return
        try:
            os.remove(self.lock)
        except OSError:
            pass
