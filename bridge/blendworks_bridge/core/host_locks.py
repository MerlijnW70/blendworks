"""File locks shared with the Node side: exclusive owner files, liveness, stale reclaim and a heartbeat process."""

import atexit
import errno
import json
import os
import subprocess
import sys
import threading
import time
import uuid

from . import host_touch

HEARTBEAT_SECONDS = 2.0
STALE_AFTER_SECONDS = 30.0
UNREADABLE_GRACE_SECONDS = 5.0
RECLAIM_GRACE_SECONDS = 10.0
STILL_ACTIVE = 259
ACCESS_DENIED = 5
QUERY_LIMITED_INFORMATION = 0x1000

REMOVE_BUDGET_SECONDS = 5.0
REMOVE_FIRST_DELAY_SECONDS = 0.005
REMOVE_CEILING_SECONDS = 0.25
SHARING_ERRORS = (errno.EPERM, errno.EACCES, errno.EBUSY)


def windows_alive(pid):
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return ctypes.get_last_error() == ACCESS_DENIED
    try:
        code = ctypes.c_ulong(0)
        if not kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code)):
            return True
        return code.value == STILL_ACTIVE
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def process_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        return windows_alive(pid)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def age_seconds(path):
    try:
        return time.time() - os.stat(path).st_mtime
    except OSError:
        return 0.0


def fresh(path):
    return age_seconds(path) <= STALE_AFTER_SECONDS


def read_owner(path):
    try:
        text = host_touch.read_shared(path)
    except FileNotFoundError:
        return None
    except OSError:
        return "unreadable"
    try:
        parsed = json.loads(text)
    except ValueError:
        return "unreadable"
    if isinstance(parsed, dict) and isinstance(parsed.get("pid"), int) and isinstance(parsed.get("token"), str):
        return parsed
    return "unreadable"


def holder_alive(path):
    owner = read_owner(path)
    if owner is None:
        return False
    if owner == "unreadable":
        return age_seconds(path) <= UNREADABLE_GRACE_SECONDS
    return process_alive(owner["pid"]) and fresh(path)


def create_exclusive(path, owner):
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except (FileExistsError, PermissionError):
        return False
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(owner))
    return True


def warn_on_stderr(message):
    print(message, file=sys.stderr, flush=True)


def busy_error(error):
    return isinstance(error, PermissionError) or error.errno in SHARING_ERRORS


def remove_lock(path, budget=REMOVE_BUDGET_SECONDS, warn=warn_on_stderr):
    started = time.monotonic()
    delay = REMOVE_FIRST_DELAY_SECONDS
    while True:
        try:
            os.unlink(path)
            return True
        except FileNotFoundError:
            return True
        except OSError as error:
            waited = time.monotonic() - started
            if not busy_error(error) or waited >= budget:
                warn(f"could not remove the lock file {path} after {waited * 1000:.0f} ms: {error}; it is left for the stale-lock check to reclaim")
                return False
            time.sleep(min(delay, max(0.001, budget - waited)))
            delay = min(REMOVE_CEILING_SECONDS, delay * 2)


def remove_quietly(path):
    remove_lock(path)


def remove_if_owned(path, token):
    owner = read_owner(path)
    if isinstance(owner, dict) and owner.get("token") == token:
        remove_quietly(path)


def new_owner(details=None):
    owner = {"pid": os.getpid(), "token": str(uuid.uuid4()), "since": int(time.time() * 1000)}
    owner.update({key: value for key, value in (details or {}).items() if value is not None})
    return owner


def reclaim_stale(path):
    guard = path + ".reclaim"
    mine = new_owner()
    if not create_exclusive(guard, mine):
        if age_seconds(guard) > RECLAIM_GRACE_SECONDS:
            remove_quietly(guard)
        return
    try:
        if read_owner(path) is not None and not holder_alive(path):
            remove_quietly(path)
    finally:
        remove_if_owned(guard, mine["token"])


class Heartbeat:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.paths = set()
        self.thread = None

    def start(self):
        if self.process is not None and self.process.poll() is None:
            return True
        try:
            self.process = subprocess.Popen(
                [sys.executable, "-I", host_touch.__file__, str(HEARTBEAT_SECONDS)],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            self.process = None
            return False
        for path in self.paths:
            self.send("+" + path)
        return True

    def send(self, line):
        try:
            self.process.stdin.write(line + "\n")
            self.process.stdin.flush()
        except (OSError, ValueError, AttributeError):
            self.process = None

    def thread_beat(self):
        while True:
            time.sleep(HEARTBEAT_SECONDS)
            with self.lock:
                paths = list(self.paths)
            for path in paths:
                try:
                    host_touch.touch(path)
                except OSError:
                    pass

    def add(self, path):
        with self.lock:
            self.paths.add(path)
            if self.start():
                self.send("+" + path)
            elif self.thread is None:
                self.thread = threading.Thread(target=self.thread_beat, daemon=True)
                self.thread.start()

    def remove(self, path):
        with self.lock:
            self.paths.discard(path)
            if self.process is not None:
                self.send("-" + path)


HEARTBEAT = Heartbeat()
HELD = {}


def release_all():
    for lock in list(HELD.values()):
        lock.release()


atexit.register(release_all)


class FileLock:
    def __init__(self, path, token):
        self.path = path
        self.token = token

    def release(self):
        if HELD.pop(self.token, None) is None:
            return False
        HEARTBEAT.remove(self.path)
        remove_if_owned(self.path, self.token)
        return True


def try_lock(path, details=None):
    owner = new_owner(details)
    if not create_exclusive(path, owner):
        if read_owner(path) is not None and not holder_alive(path):
            reclaim_stale(path)
        return None
    HEARTBEAT.add(path)
    lock = FileLock(path, owner["token"])
    HELD[owner["token"]] = lock
    return lock
