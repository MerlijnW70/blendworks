import os
import sys

DENIED_PREFIXES = ("socket.", "subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.forkpty", "os.startfile", "os.kill",
                   "ctypes.", "winreg.", "_winapi.", "urllib.", "http.", "ftplib.", "smtplib.", "telnetlib.", "imaplib.", "poplib.", "nntplib.",
                   "webbrowser.", "pty.", "msvcrt.", "sys.addaudithook", "code.__new__", "cpython.run_", "_posixsubprocess.")
PATH_EVENTS = {"open": 0, "os.listdir": 0, "os.scandir": 0, "os.chdir": 0, "os.mkdir": 0, "os.rmdir": 0, "os.remove": 0, "os.rename": 0,
               "os.replace": 0, "os.truncate": 0, "os.chmod": 0, "os.link": 0, "os.symlink": 0, "os.utime": 0, "shutil.copyfile": 0, "shutil.rmtree": 0,
               "glob.glob": 0, "os.walk": 0, "pathlib.Path.glob": 0, "pathlib.Path.rglob": 0}
WRITING_EVENTS = {"os.mkdir", "os.rmdir", "os.remove", "os.rename", "os.replace", "os.truncate", "os.chmod", "os.link", "os.symlink", "os.utime",
                  "shutil.copyfile", "shutil.rmtree"}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


class Refused(PermissionError):
    def __init__(self, kind, what):
        super().__init__(f"{kind}: {what}")
        self.kind = kind
        self.what = what


def real(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def inside(path, roots):
    target = real(path)
    return any(target == root or target.startswith(root.rstrip(os.sep) + os.sep) for root in roots)


class Guard:
    def __init__(self, workspace, readable):
        self.writable = [real(workspace)]
        self.readable = self.writable + [real(root) for root in readable]
        self.armed = False

    def opened_for_writing(self, event, args):
        if event in WRITING_EVENTS:
            return True
        if event != "open" or len(args) < 2:
            return False
        mode, flags = args[1], args[2] if len(args) > 2 else 0
        if isinstance(mode, str):
            return any(letter in mode for letter in "wax+")
        return bool((flags or 0) & WRITE_FLAGS)

    def check_path(self, event, args):
        path = args[PATH_EVENTS[event]] if args else None
        if path is None or isinstance(path, int):
            return
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        path = os.fspath(path)
        roots = self.writable if self.opened_for_writing(event, args) else self.readable
        if not inside(path, roots):
            raise Refused("path", f"{path} is outside the workspace")

    def __call__(self, event, args):
        if not self.armed:
            return
        if event.startswith(DENIED_PREFIXES):
            raise Refused("network" if event.startswith(("socket.", "urllib.", "http.", "ftplib.", "smtplib.")) else "process", event)
        if event in PATH_EVENTS:
            self.check_path(event, args)

    def arm(self):
        sys.addaudithook(self)
        self.armed = True


def wrap_file_function(owner, name, position, guard, writing):
    original = getattr(owner, name, None)
    if original is None:
        return

    def checked(*args, **kwargs):
        path = args[position] if len(args) > position else next((value for key, value in kwargs.items() if key in ("fname", "path", "fileName", "filename")), None)
        if path is not None and not inside(os.fspath(path), guard.writable if writing else guard.readable):
            raise Refused("path", f"{path} is outside the workspace")
        return original(*args, **kwargs)

    setattr(owner, name, checked)


def wrap_cad_files(cq, guard):
    for owner, name, position, writing in ((cq.exporters, "export", 1, True), (cq.Shape, "exportStep", 1, True), (cq.Shape, "exportBrep", 1, True),
                                           (cq.Shape, "exportStl", 1, True), (cq.Assembly, "save", 1, True), (cq.Assembly, "export", 1, True),
                                           (cq.importers, "importStep", 0, False), (cq.importers, "importBrep", 0, False), (cq.importers, "importDXF", 0, False),
                                           (cq.Shape, "importBrep", 0, False), (cq.Workplane, "importStep", 1, False)):
        wrap_file_function(owner, name, position, guard, writing)
