import os

from ....core import device
from ....core.errors import bad_args
from ....core.limits import FINAL_SAMPLES, HALF_TURN, MAX_LENGTH, MAX_SEED, PATH_LENGTH, RENDER_SECONDS, SHORTEST_RENDER_SECONDS
from ....core.schema import array, boolean, described, integer, names, number, obj, string
from ....core.registry import command
from ..dataset_run import run_dataset
from ..limits_dataset import (LEAST_FOCAL, LEAST_SIZE, MOST_CAMERAS, MOST_CLASSES, MOST_FOCAL, MOST_FRAMES, MOST_LIGHT_FACTOR, MOST_SIZE, MOST_VARIATIONS,
                              STEEPEST_VIEW)

CAMERA_MODES = ("orbit", "hemisphere", "given")
CALL_TIMEOUT = 1800
FOCAL = number("Focal length in millimetres on a 36 mm sensor.", LEAST_FOCAL, MOST_FOCAL)
DISTANCE = number("Metres from the subject's centre.", 0.0, MAX_LENGTH)
DEGREES = number("Degrees above the horizon.", -STEEPEST_VIEW, STEEPEST_VIEW)
SHARE = number("Factor on the scene's own value.", 0.0, MOST_LIGHT_FACTOR)
CAMERAS = obj({
    "mode": string("orbit: around the subject at a sampled height; hemisphere: anywhere above it; given: the named cameras in turn.", list(CAMERA_MODES), "orbit"),
    "names": names("given: cameras in the scene, used in turn.", 1, MOST_CAMERAS),
    "distance": array(DISTANCE, "orbit, hemisphere: [nearest, farthest] distance; a camera never comes closer than the distance that keeps the subject in frame. Default: 1 to 1.35 times that distance.", 2, 2),
    "focal_mm": array(FOCAL, "orbit, hemisphere: [shortest, longest] lens sampled per frame (default [35, 60]).", 2, 2),
    "elevation": array(DEGREES, "orbit, hemisphere: [lowest, highest] camera height angle (orbit default [10, 40], hemisphere [5, 85]).", 2, 2),
}, [])
LIGHTING = obj({
    "energy": array(SHARE, "[lowest, highest] factor on every light's power, sampled per frame.", 2, 2),
    "world_strength": array(SHARE, "[lowest, highest] factor on the world's background or sky strength, sampled per frame.", 2, 2),
    "turn_degrees": number("Turn sun lights about the vertical by up to this many degrees either way, sampled per frame.", 0.0, HALF_TURN),
}, [])
CLASS_PAIR = obj({"from": string("A class name as the scene gives it: a recipe, a role, a kind or a name stem."),
                  "to": string("The class to use instead.")}, ["from", "to"])


@command(
    "dataset_render",
    "Render a labelled dataset: frames with depth, normals, instance, class and part masks, boxes, 3D boxes, cameras, a manifest and COCO files.",
    {
        "path": string("Output folder in the workspace; the dataset is written into it.", max_length=PATH_LENGTH),
        "objects": names("Objects to label with all their parts. Default: every visible object.", 1),
        "frames": integer("Frames per variant.", 1, MOST_FRAMES, 8),
        "seed": integer("Seed of the cameras, lights and variants; the same inputs and seed give the same labels and cameras.", 0, MAX_SEED, 0),
        "cameras": described(CAMERAS, "Where the cameras stand: sampled around the subject (orbit, hemisphere) or the scene's own cameras (given). Default: orbit."),
        "lighting": described(LIGHTING, "Light variation sampled per frame from the seed; the scene's lights and world are restored after each frame. Default: none."),
        "width": integer("Frame width in pixels.", LEAST_SIZE, MOST_SIZE, 640),
        "height": integer("Frame height in pixels.", LEAST_SIZE, MOST_SIZE, 480),
        "samples": integer("Beauty samples per pixel.", 1, FINAL_SAMPLES, 64),
        "time_limit": number("Seconds of sampling per beauty render.", SHORTEST_RENDER_SECONDS, RENDER_SECONDS, 60.0),
        "device": string("auto: GPU when usable, else CPU; gpu; cpu. Default: BLENDWORKS_DEVICE or auto.", list(device.MODES)),
        "variations": integer("Rebuild every labelled recipe object this many more times with other seeds, species and ages, and render every frame of each.", 0, MOST_VARIATIONS, 0),
        "class_map": array(CLASS_PAIR, "Rename classes, at object and part level.", 1, MOST_CLASSES),
        "overwrite": boolean("Write into a folder that already holds a dataset.", False),
    },
    ["path"],
    writes_files=True,
    renders=True,
    destructive_when="the folder already holds a dataset and overwrite is true",
    slow=True,
    timeout=CALL_TIMEOUT,
    max_timeout=CALL_TIMEOUT,
    family="photography",
    intents=("make training data from this scene", "render a labelled dataset with masks and boxes", "segmentation masks of every part of the chair",
             "COCO annotations for synthetic images", "depth and normal maps with instance masks for machine learning"),
    nearest=(("render_final", "for one picture without labels"),),
)
def dataset_render(ctx, args):
    cameras = args.get("cameras") or {"mode": "orbit"}
    if cameras.get("mode", "orbit") == "given" and not cameras.get("names"):
        raise bad_args("cameras mode given needs names")
    for key in ("distance", "focal_mm", "elevation"):
        if key in cameras and cameras[key][0] > cameras[key][1]:
            raise bad_args(f"cameras {key}: the first value is the lower bound")
    root = ctx.workspace.resolve(args["path"])
    if os.path.isfile(os.path.join(root, "manifest.json")) and not args["overwrite"]:
        raise bad_args(f"{args['path']} already holds a dataset; pass overwrite true to replace it")
    return run_dataset(ctx, dict(args, cameras=dict({"mode": "orbit"}, **cameras)), root)
