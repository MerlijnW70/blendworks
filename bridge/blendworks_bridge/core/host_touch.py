"""Read and touch lock files without blocking their deletion; run as a script it is the heartbeat process."""

import os
import sys
import threading
import time

GENERIC_READ = 0x80000000
FILE_WRITE_ATTRIBUTES = 0x100
SHARE_ALL = 0x1 | 0x2 | 0x4
OPEN_EXISTING = 3
BACKUP_SEMANTICS = 0x02000000
INVALID_HANDLE = -1


def kernel():
    import ctypes
    from ctypes import wintypes

    library = ctypes.WinDLL("kernel32", use_last_error=True)
    library.CreateFileW.restype = wintypes.HANDLE
    library.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    return library


def shared_handle(path, access, flags=0):
    import ctypes

    library = kernel()
    handle = library.CreateFileW(os.fspath(path), access, SHARE_ALL, None, OPEN_EXISTING, flags, None)
    if handle is None or handle == ctypes.c_void_p(INVALID_HANDLE).value:
        code = ctypes.get_last_error()
        raise OSError(None, ctypes.FormatError(code), os.fspath(path), code)
    return library, handle


def open_shared(path):
    if os.name != "nt":
        return open(path, encoding="utf-8")
    import msvcrt

    library, handle = shared_handle(path, GENERIC_READ)
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    except OSError:
        library.CloseHandle(handle)
        raise
    return os.fdopen(descriptor, encoding="utf-8")


def read_shared(path):
    with open_shared(path) as handle:
        return handle.read()


def touch(path):
    if os.name != "nt":
        os.utime(path, None)
        return
    import ctypes
    from ctypes import wintypes

    library, handle = shared_handle(path, FILE_WRITE_ATTRIBUTES, BACKUP_SEMANTICS)
    try:
        now = wintypes.FILETIME()
        library.GetSystemTimeAsFileTime(ctypes.byref(now))
        if not library.SetFileTime(handle, None, ctypes.byref(now), ctypes.byref(now)):
            code = ctypes.get_last_error()
            raise OSError(None, ctypes.FormatError(code), os.fspath(path), code)
    finally:
        library.CloseHandle(handle)


def beat(interval):
    paths = set()
    guard = threading.Lock()

    def read():
        for line in sys.stdin:
            line = line.rstrip("\n")
            with guard:
                if line.startswith("+"):
                    paths.add(line[1:])
                elif line.startswith("-"):
                    paths.discard(line[1:])
        os._exit(0)

    threading.Thread(target=read, daemon=True).start()
    while True:
        time.sleep(interval)
        with guard:
            current = list(paths)
        for path in current:
            try:
                touch(path)
            except OSError:
                with guard:
                    paths.discard(path)


if __name__ == "__main__":
    beat(float(sys.argv[1]))
