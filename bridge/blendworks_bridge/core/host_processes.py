"""Parent processes of this Blender, so a slot its launcher already holds is not taken twice."""

import os
import subprocess
import sys

SNAPSHOT_PROCESSES = 0x2
MAX_PATH = 260
MAX_DEPTH = 64


def windows_parents():
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * MAX_PATH),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(SNAPSHOT_PROCESSES, 0)
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return {}
    parents = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        found = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while found:
            parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            found = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return parents


def linux_parent(pid):
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as handle:
            stat = handle.read()
    except OSError:
        return None
    fields = stat[stat.rfind(")") + 2:].split()
    return int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else None


def ps_parent(pid):
    try:
        text = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return int(text) if text.isdigit() else None


def ancestors(pid=None):
    pid = os.getpid() if pid is None else pid
    if sys.platform == "win32":
        table = windows_parents()
        parent_of = table.get
    elif os.path.isdir("/proc"):
        parent_of = linux_parent
    else:
        parent_of = ps_parent
    out = []
    current = pid
    for _ in range(MAX_DEPTH):
        parent = parent_of(current)
        if not parent or parent == current or parent in out:
            break
        out.append(parent)
        current = parent
    return out
