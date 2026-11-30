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
SKY_OBJECTS = Hook("sky_objects")
WET_MATERIALS = Hook("wet_materials")
WEATHER_REMOVAL = Hook("weather_removal")
ATMOSPHERE = Hook("atmosphere")
CLOUD_RENDERING = Hook("cloud_rendering")
ILLUMINANT = Hook("illuminant")
LIQUID_RENDERING = Hook("liquid_rendering")
OCCLUDERS = Hook("occluders")
HOOKS = (EXPORT_COMPANIONS, EXPORT_SKIPS, EXPORT_PREPARATIONS, GLB_ARGUMENTS, GLB_FINISH, NEW_SCENE, SCENE_RESET, BEFORE_COMMAND, AFTER_COMMAND,
         MATERIAL_DETAILS, SKY_OBJECTS, WET_MATERIALS, WEATHER_REMOVAL, ATMOSPHERE, CLOUD_RENDERING, ILLUMINANT, LIQUID_RENDERING, OCCLUDERS)
