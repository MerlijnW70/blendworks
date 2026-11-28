"""Slot client scopes: a machine slot per process or per command for Blender run without Node, and the GPU slot."""

import contextlib
import os
import sys

from . import host_queue

PROCESS = "process"
COMMAND = "command"
NONE = "none"
SCOPES = (PROCESS, COMMAND, NONE)


class State:
    process_lock = None
    launcher = False
    warned = False


def covered():
    return bool(os.environ.get(host_queue.HELD_VARIABLE, "").strip())


def launched_under_a_slot():
    try:
        return host_queue.launcher_holds(host_queue.ensure_directory())
    except OSError:
        return False


def warn_once(error):
    if not State.warned:
        State.warned = True
        print(f"blendworks: running without a machine slot: {error}", file=sys.stderr, flush=True)


def cover(lock):
    os.environ[host_queue.HELD_VARIABLE] = lock.path


def uncover(lock):
    if os.environ.get(host_queue.HELD_VARIABLE) == lock.path:
        del os.environ[host_queue.HELD_VARIABLE]


def take_machine(label=None, directory=None, jobs=None):
    try:
        lock, waited = host_queue.Request(host_queue.MACHINE, jobs=jobs, label=label, directory=directory).acquire()
    except OSError as error:
        warn_once(error)
        return None
    cover(lock)
    return lock


def hold_for_process(label=None, directory=None, jobs=None):
    if State.process_lock is not None or State.launcher or covered():
        return State.process_lock
    if launched_under_a_slot():
        State.launcher = True
        return None
    State.process_lock = take_machine(label, directory, jobs)
    return State.process_lock


@contextlib.contextmanager
def machine_slot(scope):
    if scope == NONE or covered():
        yield None
        return
    if scope == COMMAND and launched_under_a_slot():
        yield None
        return
    if scope == PROCESS:
        yield hold_for_process()
        return
    lock = take_machine()
    try:
        yield lock
    finally:
        if lock is not None:
            uncover(lock)
            lock.release()


class GpuLease:
    def __init__(self, lock, waited):
        self.lock = lock
        self.waited = waited

    def release(self):
        if self.lock is not None:
            self.lock.release()
            self.lock = None


def take_gpu(gpus=1, wait_seconds=None, directory=None, jobs=None, label=None):
    try:
        request = host_queue.Request(host_queue.GPU, jobs=jobs if jobs is not None else host_queue.gpu_jobs(gpus), label=label, directory=directory)
        lock, waited = request.acquire(timeout=wait_seconds)
    except OSError as error:
        warn_once(error)
        return GpuLease(None, 0.0), True
    return GpuLease(lock, waited), lock is not None
