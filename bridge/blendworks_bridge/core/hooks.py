"""Named hook points the core calls in a fixed order; packs add their contributions when they register."""


class Hook:
    def __init__(self, name):
        self.name = name
        self.entries = []

    def add(self, order, contribution):
        self.entries.append((order, contribution))
        self.entries.sort(key=lambda entry: entry[0])
        return contribution

    def contributions(self):
        return [contribution for _, contribution in self.entries]


EXPORT_COMPANIONS = Hook("export_companions")
EXPORT_SKIPS = Hook("export_skips")
EXPORT_PREPARATIONS = Hook("export_preparations")
GLB_ARGUMENTS = Hook("glb_arguments")
GLB_FINISH = Hook("glb_finish")
NEW_SCENE = Hook("new_scene")
SCENE_RESET = Hook("scene_reset")
BEFORE_COMMAND = Hook("before_command")
AFTER_COMMAND = Hook("after_command")
MATERIAL_DETAILS = Hook("material_details")
HOOKS = (EXPORT_COMPANIONS, EXPORT_SKIPS, EXPORT_PREPARATIONS, GLB_ARGUMENTS, GLB_FINISH, NEW_SCENE, SCENE_RESET, BEFORE_COMMAND, AFTER_COMMAND,
         MATERIAL_DETAILS)
