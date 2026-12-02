"""The composer's command runner: runs pack commands through the session's own path and traces each new object to its element."""

import time

import bpy

from ...core.errors import BridgeError, bad_args


class Calls:
    def __init__(self, ctx):
        self.handler = ctx.handler
        self.log = []
        self.objects = {}
        self.element = None

    def __call__(self, name, /, **args):
        command = self.handler.registry.get(name)
        if command is None:
            raise bad_args(f"the composer needs the command {name}, which no loaded pack registers")
        before = set(bpy.data.objects.keys())
        started = time.perf_counter()
        result = self.handler.execute(command, self.handler.cleaned(command, args))
        self.log.append({"cmd": name, "element": self.element, "seconds": round(time.perf_counter() - started, 3)})
        for made in sorted(set(bpy.data.objects.keys()) - before):
            self.objects.setdefault(made, self.element)
        return result

    def attempt(self, name, /, **args):
        try:
            return self(name, **args)
        except BridgeError:
            return None

    def working_on(self, element):
        self.element = element
        return self

    def traced(self):
        alive = set(bpy.data.objects.keys())
        return [{"object": name, "element": element} for name, element in sorted(self.objects.items()) if name in alive]
