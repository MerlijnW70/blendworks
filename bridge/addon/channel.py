"""Authenticated desktop channel: the per-start token file and the hello both sides prove it with."""

import hashlib
import hmac
import json
import os
import re
import secrets
import threading

GREETING = "blendworks"
VERSION = 1
TOKEN_BYTES = 32
NONCE_PATTERN = re.compile(r"^[0-9a-f]{32,128}$")
HELLO_MAX_BYTES = 1024
HELLO_SECONDS = 5.0
TOKEN_DIR_VARIABLE = "BLENDWORKS_TOKEN_DIR"
CLIENT_ROLE = "client"
BRIDGE_ROLE = "bridge"


def token_folder(environ=None):
    environ = os.environ if environ is None else environ
    chosen = environ.get(TOKEN_DIR_VARIABLE, "").strip()
    return os.path.abspath(chosen) if chosen else os.path.join(os.path.expanduser("~"), ".blendworks")


def token_path(port, environ=None):
    return os.path.join(token_folder(environ), f"desktop-{int(port)}.token")


def proof(token, role, nonce):
    return hmac.new(token.encode("ascii"), f"{GREETING} {role} {nonce}".encode("ascii"), hashlib.sha256).hexdigest()


def private_folder(folder):
    os.makedirs(folder, mode=0o700, exist_ok=True)
    if os.name != "nt":
        os.chmod(folder, 0o700)


def write_token(port, pid, environ=None):
    path = token_path(port, environ)
    private_folder(os.path.dirname(path))
    token = secrets.token_hex(TOKEN_BYTES)
    partial = f"{path}.{pid}.{secrets.token_hex(4)}.partial"
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"port": int(port), "pid": int(pid), "token": token}))
        os.replace(partial, path)
    except OSError:
        remove_file(partial)
        raise
    return path, token


def remove_token(path, token):
    try:
        with open(path, encoding="utf-8") as handle:
            current = json.load(handle).get("token")
    except (OSError, ValueError, AttributeError):
        return
    if current == token:
        remove_file(path)


def remove_file(path):
    try:
        os.remove(path)
    except OSError:
        pass


class Gate:
    def __init__(self, token):
        self.token = token
        self.seen = set()
        self.lock = threading.Lock()

    def answer(self, line):
        if not isinstance(line, bytes) or not line.endswith(b"\n"):
            return None
        try:
            hello = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None
        if not isinstance(hello, dict) or hello.get("hello") != GREETING or hello.get("version") != VERSION:
            return None
        nonce = hello.get("nonce")
        offered = hello.get("proof")
        if not isinstance(nonce, str) or not NONCE_PATTERN.match(nonce) or not isinstance(offered, str):
            return None
        if not hmac.compare_digest(offered.encode("ascii", "replace"), proof(self.token, CLIENT_ROLE, nonce).encode("ascii")):
            return None
        with self.lock:
            if nonce in self.seen:
                return None
            self.seen.add(nonce)
        return json.dumps({"hello": GREETING, "version": VERSION, "proof": proof(self.token, BRIDGE_ROLE, nonce)}).encode("utf-8") + b"\n"
