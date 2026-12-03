import math
import random

import bpy
from mathutils import Matrix

STRENGTH_SOCKETS = ("Strength", "Sun Intensity")


class LightVariation:
    def __init__(self, scene, options, seed, frame):
        self.scene = scene
        self.options = options or {}
        self.rng = random.Random(f"dataset-light:{seed}:{frame}")
        self.saved = []
        self.report = {}

    def __enter__(self):
        energy = self.options.get("energy")
        if energy:
            factor = self.rng.uniform(*energy)
            self.report["energy_factor"] = round(factor, 6)
            for light in sorted((obj for obj in self.scene.objects if obj.type == "LIGHT"), key=lambda obj: obj.name):
                self.keep(light.data, "energy")
                light.data.energy *= factor
        turn = self.options.get("turn_degrees", 0.0)
        if turn:
            angle = self.rng.uniform(-turn, turn)
            self.report["turn_degrees"] = round(angle, 6)
            for light in sorted((obj for obj in self.scene.objects if obj.type == "LIGHT" and obj.data.type == "SUN"), key=lambda obj: obj.name):
                for name in ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale"):
                    self.keep(light, name, tuple(getattr(light, name)))
                light.matrix_world = Matrix.Rotation(math.radians(angle), 4, "Z") @ light.matrix_world
        strength = self.options.get("world_strength")
        world = self.scene.world
        if strength and world is not None and world.node_tree is not None:
            factor = self.rng.uniform(*strength)
            self.report["world_factor"] = round(factor, 6)
            for node in world.node_tree.nodes:
                for name in STRENGTH_SOCKETS:
                    socket = node.inputs.get(name) if hasattr(node, "inputs") else None
                    if socket is not None and not socket.is_linked and hasattr(socket, "default_value"):
                        self.keep(socket, "default_value")
                        socket.default_value *= factor
        return self

    def keep(self, owner, name, value=None):
        self.saved.append((owner, name, getattr(owner, name) if value is None else value))

    def __exit__(self, kind, error, trace):
        for owner, name, value in reversed(self.saved):
            setattr(owner, name, value)
        self.saved = []
        bpy.context.view_layer.update()
        return False
