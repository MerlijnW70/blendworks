import contextlib
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.core import device, host_locks, host_processes, host_queue, host_slots

STUB_GPU = [{"backend": "OPTIX", "devices": ["Stub GPU"], "usable": True, "reason": ""}]


@contextlib.contextmanager
def environment(**values):
    saved = {name: os.environ.get(name) for name in values}
    try:
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


@contextlib.contextmanager
def patched(owner, name, value):
    saved = getattr(owner, name)
    setattr(owner, name, value)
    try:
        yield
    finally:
        setattr(owner, name, saved)


def private_queue(jobs="1", gpu_jobs="1"):
    folder = tempfile.mkdtemp(prefix="blendworks-host-slots-")
    return folder, environment(BLENDWORKS_SLOTS_DIR=folder, BLENDWORKS_JOBS=jobs, BLENDWORKS_GPU_JOBS=gpu_jobs, BLENDWORKS_SLOT_HELD=None)


def test_machine_directory_is_per_user_and_ignores_the_checkout(bridge):
    windows = host_queue.machine_directory({"LOCALAPPDATA": "C:\\Users\\me\\AppData\\Local"}, "win32", "C:\\Users\\me")
    assert windows == os.path.join("C:\\Users\\me\\AppData\\Local", "blendworks", "slots")
    assert host_queue.machine_directory({}, "linux", "/home/me") == os.path.join("/home/me", ".cache", "blendworks", "slots")
    assert host_queue.machine_directory({"XDG_CACHE_HOME": "/var/cache/me", "BLENDWORKS_CACHE": "/repo/.cache"}, "linux", "/home/me") == os.path.join("/var/cache/me", "blendworks", "slots")
    assert host_queue.machine_directory({"BLENDWORKS_SLOTS_DIR": "/shared/slots"}, "linux", "/home/me") == os.path.abspath("/shared/slots")


def test_a_machine_slot_blocks_the_next_request_until_it_is_released(bridge):
    folder, scope = private_queue()
    with scope:
        first = host_slots.take_machine(label="first")
        assert first is not None and os.path.dirname(first.path) == folder
        assert os.environ[host_queue.HELD_VARIABLE] == first.path
        owner = host_locks.read_owner(first.path)
        assert owner["pid"] == os.getpid() and owner["checkout"] == host_queue.CHECKOUT and owner["label"] == "first"
        lock, waited = host_queue.Request(host_queue.MACHINE, label="second").acquire(timeout=0.4)
        assert lock is None and waited >= 0.4
        host_slots.uncover(first)
        first.release()
        lock, waited = host_queue.Request(host_queue.MACHINE, label="third").acquire(timeout=5.0)
        assert lock is not None
        lock.release()
        assert not os.listdir(os.path.join(folder, "queue"))


def test_command_scope_takes_and_frees_a_slot_unless_a_caller_already_holds_one(bridge):
    folder, scope = private_queue()
    with scope:
        with host_slots.machine_slot(host_slots.COMMAND) as lock:
            assert lock is not None and os.path.exists(lock.path)
            assert host_slots.covered()
        assert not os.path.exists(lock.path) and not host_slots.covered()
        with environment(BLENDWORKS_SLOT_HELD="held by the caller"):
            with host_slots.machine_slot(host_slots.COMMAND) as inner:
                assert inner is None
        assert [name for name in os.listdir(folder) if name.endswith(".lock")] == []


def test_a_dead_holder_is_reclaimed(bridge):
    folder, scope = private_queue()
    with scope:
        path = host_queue.lock_path(folder, host_queue.MACHINE, 0)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": 2000000000, "token": "left behind", "since": 0}))
        lock, waited = host_queue.Request(host_queue.MACHINE, label="after the crash").acquire(timeout=5.0)
        assert lock is not None and lock.path == path
        lock.release()


def test_the_heartbeat_keeps_a_held_lock_fresh(bridge):
    folder, scope = private_queue()
    with scope:
        lock = host_slots.take_machine(label="beating")
        try:
            os.utime(lock.path, (0, 0))
            for _ in range(75):
                if host_locks.fresh(lock.path):
                    break
                time.sleep(0.2)
            assert host_locks.fresh(lock.path)
            assert host_locks.HEARTBEAT.process is not None and host_locks.HEARTBEAT.process.poll() is None
        finally:
            host_slots.uncover(lock)
            lock.release()


def test_a_gpu_render_falls_back_to_the_cpu_only_when_the_caller_allows_it(bridge):
    folder, scope = private_queue()
    with scope, patched(device, "probe_backends", lambda: STUB_GPU):
        lease, granted = host_slots.take_gpu(label="another render")
        assert granted
        try:
            bridge.ok("add_primitive", type="cube")
            result = bridge.ok("render_preview", resolution=64, samples=1, engine="cycles", device="auto", gpu_wait=0.5)
            assert result["device"]["device"] == "cpu"
            assert "GPU slot" in result["device"]["fallback"] and result["device"]["gpu_wait_seconds"] >= 0.5
        finally:
            lease.release()
        choice, own = device.claim_gpu(device.choose_device("auto"), 5.0)
        try:
            assert choice.device == "gpu" and own.lock is not None
            assert os.path.exists(host_queue.lock_path(folder, host_queue.GPU, 0))
        finally:
            own.release()


def test_gpu_slots_follow_the_gpu_count_unless_set(bridge):
    with environment(BLENDWORKS_GPU_JOBS=None):
        assert host_queue.gpu_jobs(1) == 1 and host_queue.gpu_jobs(3) == 3 and host_queue.gpu_jobs(0) == 1
    with environment(BLENDWORKS_GPU_JOBS="2"):
        assert host_queue.gpu_jobs(1) == 2


def test_a_slot_held_by_the_launcher_covers_this_blender(bridge):
    folder, scope = private_queue()
    with scope:
        path = host_queue.lock_path(folder, host_queue.MACHINE, 0)
        assert not host_queue.launcher_holds(folder)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getppid(), "token": "launcher", "since": 0}))
        assert os.getppid() in host_processes.ancestors()
        assert host_queue.launcher_holds(folder)
        with host_slots.machine_slot(host_slots.COMMAND) as lock:
            assert lock is None
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": 2000000000, "token": "stranger", "since": 0}))
        assert not host_queue.launcher_holds(folder)
        with open(os.path.join(folder, "slot-0.child"), "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "token": "launcher"}))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getppid(), "token": "launcher", "since": 0}))
        assert host_queue.launcher_holds(folder, pid=os.getpid())
        host_locks.remove_quietly(path)


run(globals())
