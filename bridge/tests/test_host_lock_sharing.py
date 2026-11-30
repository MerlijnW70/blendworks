import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.core import host_locks, host_touch

HOLDER = "import sys, time\nhandle = open(sys.argv[1])\nprint('open', flush=True)\ntime.sleep(float(sys.argv[2]))\nhandle.close()\n"


def windows_only():
    if os.name != "nt":
        print("skip: only Windows refuses to delete a file another process holds open")
        return False
    return True


def lock_file(name="slot-0.lock"):
    path = os.path.join(tempfile.mkdtemp(prefix="blendworks-lock-sharing-"), name)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('{"pid": 1, "token": "t", "since": 0}')
    return path


def hold_open(path, seconds):
    child = subprocess.Popen([sys.executable, "-I", "-c", HOLDER, path, str(seconds)], stdout=subprocess.PIPE, text=True)
    assert child.stdout.readline().strip() == "open"
    return child


def test_a_release_waits_out_another_process_that_holds_the_file(bridge):
    if not windows_only():
        return
    path = lock_file()
    lock = host_locks.FileLock(path, "t")
    host_locks.HELD["t"] = lock
    holder = hold_open(path, 0.8)
    try:
        assert lock.release()
        assert not os.path.exists(path)
    finally:
        holder.wait()


def test_a_shared_reader_does_not_block_deletion(bridge):
    if not windows_only():
        return
    path = lock_file()
    reader = host_touch.open_shared(path)
    try:
        assert '"token"' in reader.read()
        warnings = []
        assert host_locks.remove_lock(path, budget=0.3, warn=warnings.append), warnings
    finally:
        reader.close()
    assert not os.path.exists(path)
    assert host_locks.read_owner(path) is None


def test_the_heartbeat_touch_does_not_block_deletion(bridge):
    if not windows_only():
        return
    path = lock_file()
    host_touch.touch(path)
    holder = host_touch.open_shared(path)
    try:
        host_touch.touch(path)
        assert host_locks.remove_lock(path, budget=0.3, warn=lambda message: None)
    finally:
        holder.close()


def test_a_removal_past_the_bound_names_the_file_and_the_error(bridge):
    if not windows_only():
        return
    path = lock_file()
    holder = hold_open(path, 4.0)
    try:
        warnings = []
        assert host_locks.remove_lock(path, budget=0.3, warn=warnings.append) is False
        assert len(warnings) == 1 and path in warnings[0] and "WinError 32" in warnings[0]
    finally:
        holder.wait()
    assert host_locks.remove_lock(path)


run(globals())
