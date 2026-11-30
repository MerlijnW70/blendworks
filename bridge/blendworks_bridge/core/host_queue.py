"""Machine-wide Blender and GPU slots, taken from inside Blender with the same lock protocol as the Node side."""

import json
import os
import sys
import tempfile
import time
import uuid

from . import host_locks, host_processes
from .workers import cgroup_cpus

SLOTS_VARIABLE = "BLENDWORKS_SLOTS_DIR"
JOBS_VARIABLE = "BLENDWORKS_JOBS"
GPU_JOBS_VARIABLE = "BLENDWORKS_GPU_JOBS"
HELD_VARIABLE = "BLENDWORKS_SLOT_HELD"
HOST_JOBS = 2
SANDBOX_THREADS = 2
POLL_SECONDS = 0.1
REPORT_EVERY_SECONDS = 60.0
CHECKOUT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class Pool:
    def __init__(self, prefix, queue, title, gated):
        self.prefix = prefix
        self.queue = queue
        self.title = title
        self.gated = gated


MACHINE = Pool("slot", "queue", "Blender", True)
GPU = Pool("gpu", "gpu-queue", "GPU", False)


def whole_number(variable, fallback):
    text = os.environ.get(variable, "").strip()
    if text == "":
        return fallback
    if not text.isdigit() or int(text) < 1:
        raise ValueError(f'{variable} must be a whole number of at least 1, not "{text}"')
    return int(text)


def default_jobs():
    logical = os.cpu_count() or 1
    quota = cgroup_cpus()
    if quota is not None:
        return max(1, min(logical, quota) // SANDBOX_THREADS)
    return min(HOST_JOBS, logical)


def machine_jobs():
    return whole_number(JOBS_VARIABLE, default_jobs())


def gpu_jobs(gpus=1):
    return whole_number(GPU_JOBS_VARIABLE, max(1, gpus))


def machine_directory(environ=None, platform=None, home=None):
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    home = os.path.expanduser("~") if home is None else home
    requested = environ.get(SLOTS_VARIABLE, "").strip()
    if requested:
        return os.path.abspath(requested)
    if platform == "win32":
        local = environ.get("LOCALAPPDATA", "")
        base = local if local else os.path.join(home, "AppData", "Local")
        return os.path.join(base, "blendworks", "slots")
    if platform == "darwin":
        return os.path.join(home, "Library", "Caches", "blendworks", "slots")
    cache = environ.get("XDG_CACHE_HOME", "")
    base = cache if cache.startswith("/") else os.path.join(home, ".cache")
    return os.path.join(base, "blendworks", "slots")


def writable(folder):
    os.makedirs(folder, exist_ok=True)
    if not os.access(folder, os.W_OK):
        raise PermissionError(f"{folder} is not writable")
    return folder


def ensure_directory():
    try:
        return writable(machine_directory())
    except OSError:
        if os.environ.get(SLOTS_VARIABLE, "").strip():
            raise
        return writable(os.path.join(tempfile.gettempdir(), "blendworks", "slots"))


def script_label():
    args = sys.argv
    for flag in ("--python", "-P"):
        if flag in args and args.index(flag) + 1 < len(args):
            return "blender " + os.path.basename(args[args.index(flag) + 1])
    return "blender session"


def lock_path(directory, pool, index):
    return os.path.join(directory, f"{pool.prefix}-{index}.lock")


def busy(directory, pool, jobs):
    return sum(1 for index in range(jobs) if host_locks.holder_alive(lock_path(directory, pool, index)))


def holders(directory, pool):
    out = []
    try:
        names = os.listdir(directory)
    except OSError:
        return out
    for name in sorted(names):
        if not (name.startswith(pool.prefix + "-") and name.endswith(".lock")):
            continue
        path = os.path.join(directory, name)
        owner = host_locks.read_owner(path)
        if isinstance(owner, dict) and host_locks.holder_alive(path):
            out.append(owner)
    return out


def launcher_holds(directory, pid=None):
    pid = os.getpid() if pid is None else pid
    owners = {}
    for owner in holders(directory, MACHINE):
        owners[owner["token"]] = owner["pid"]
    children = set()
    for name in os.listdir(directory) if os.path.isdir(directory) else []:
        if name.startswith(MACHINE.prefix + "-") and name.endswith(".child"):
            child = host_locks.read_owner(os.path.join(directory, name))
            if isinstance(child, dict) and child["token"] in owners:
                children.add(child["pid"])
    if pid in children:
        return True
    holding = set(owners.values())
    return bool(holding) and any(parent in holding for parent in host_processes.ancestors(pid))


class Ticket:
    sequence = 0

    def __init__(self, directory, pool, label):
        self.folder = os.path.join(directory, pool.queue)
        os.makedirs(self.folder, exist_ok=True)
        Ticket.sequence = (Ticket.sequence + 1) % 1000000
        stamp = int(time.time() * 1000)
        self.name = f"{stamp:015d}-{Ticket.sequence:06d}-{os.getpid()}-{uuid.uuid4().hex[:8]}.ticket"
        self.path = os.path.join(self.folder, self.name)
        with open(self.path, "x", encoding="utf-8") as handle:
            handle.write(json.dumps({"label": label, "checkout": CHECKOUT, "held": False}))
        host_locks.HEARTBEAT.add(self.path)

    def waiting(self):
        out = []
        try:
            names = sorted(os.listdir(self.folder))
        except OSError:
            return out
        for name in names:
            parts = name.split("-")
            if not name.endswith(".ticket") or len(parts) != 4 or not parts[2].isdigit():
                continue
            path = os.path.join(self.folder, name)
            if not host_locks.process_alive(int(parts[2])) or not host_locks.fresh(path):
                host_locks.remove_quietly(path)
                continue
            out.append(name)
        return out

    def ahead(self):
        return sum(1 for name in self.waiting() if name < self.name)

    def position(self):
        names = self.waiting()
        return (names.index(self.name) + 1 if self.name in names else 0), len(names)

    def leave(self):
        host_locks.HEARTBEAT.remove(self.path)
        host_locks.remove_quietly(self.path)


class Request:
    def __init__(self, pool, jobs=None, label=None, directory=None, report=None, every=REPORT_EVERY_SECONDS):
        self.pool = pool
        self.directory = directory or ensure_directory()
        self.jobs = jobs if jobs is not None else (machine_jobs() if pool is MACHINE else gpu_jobs())
        self.label = label or script_label()
        self.report = report or print_lines
        self.every = every
        self.reported = 0

    def details(self):
        return {"checkout": CHECKOUT, "label": self.label, "file": self.label, "stage": "blender"}

    def take_free(self):
        if busy(self.directory, self.pool, self.jobs) >= self.jobs:
            return None
        gate = None
        if self.pool.gated:
            gate_folder = self.directory + "-gate"
            os.makedirs(gate_folder, exist_ok=True)
            gate = host_locks.try_lock(os.path.join(gate_folder, "memory.lock"))
            if gate is None:
                return None
        try:
            for index in range(self.jobs):
                lock = host_locks.try_lock(lock_path(self.directory, self.pool, index), self.details())
                if lock is not None:
                    return lock
            return None
        finally:
            if gate is not None:
                gate.release()

    def tick(self, ticket, started):
        waited = time.monotonic() - started
        due = int(waited // self.every)
        if due <= self.reported:
            return
        self.reported = due
        place, count = ticket.position()
        held = holders(self.directory, self.pool)
        lines = [f"waiting {waited / 60:.1f} min for one of {self.jobs} {self.pool.title} slots in {self.directory}: position {place} of {count} in the queue, {len(held)} held"]
        lines += [f"  pid {owner['pid']}, checkout {owner.get('checkout', 'unknown')}, label {owner.get('label', owner.get('file', 'unknown'))}" for owner in held]
        self.report(lines)

    def acquire(self, timeout=None):
        ticket = Ticket(self.directory, self.pool, self.label)
        started = time.monotonic()
        try:
            while True:
                free = max(1, self.jobs - busy(self.directory, self.pool, self.jobs))
                if ticket.ahead() < free:
                    lock = self.take_free()
                    if lock is not None:
                        return lock, time.monotonic() - started
                if timeout is not None and time.monotonic() - started >= timeout:
                    return None, time.monotonic() - started
                self.tick(ticket, started)
                time.sleep(POLL_SECONDS)
        finally:
            ticket.leave()


def print_lines(lines):
    for line in lines:
        print(line, file=sys.stderr, flush=True)
