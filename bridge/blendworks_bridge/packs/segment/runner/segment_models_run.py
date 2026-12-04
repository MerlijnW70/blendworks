import os

import numpy
import onnxruntime

from segment_resize import box_of, deepest_point, network_input, resized

SIDE = 1024
CPU = "CPUExecutionProvider"
CUDA = "CUDAExecutionProvider"


def providers_for(device):
    if device == "cpu" or CUDA not in onnxruntime.get_available_providers():
        return [CPU]
    if hasattr(onnxruntime, "preload_dlls"):
        try:
            onnxruntime.preload_dlls()
        except Exception:
            return [CPU]
    return [CUDA, CPU]


def session(path, providers):
    try:
        return onnxruntime.InferenceSession(path, providers=providers)
    except Exception:
        if providers == [CPU]:
            raise
        return onnxruntime.InferenceSession(path, providers=[CPU])


class Matte:
    def __init__(self, folder, providers):
        self.session = session(os.path.join(folder, "onnx", "model.onnx"), providers)
        self.input = self.session.get_inputs()[0].name

    def __call__(self, rgb):
        logits = self.session.run(None, {self.input: network_input(rgb, SIDE)})[0][0, 0]
        soft = 1.0 / (1.0 + numpy.exp(-logits.astype(numpy.float32)))
        return resized(soft, rgb.shape[0], rgb.shape[1]).astype(numpy.float32)


class Prompted:
    def __init__(self, folder, providers):
        self.encoder = session(os.path.join(folder, "onnx", "vision_encoder.onnx"), providers)
        self.decoder = session(os.path.join(folder, "onnx", "prompt_encoder_mask_decoder.onnx"), providers)
        self.embedding = None
        self.size = None

    def embed(self, rgb):
        self.size = rgb.shape[:2]
        self.embedding = self.encoder.run(None, {self.encoder.get_inputs()[0].name: network_input(rgb, SIDE)})

    def predict(self, points=(), labels=(), box=None):
        height, width = self.size
        scale = numpy.array([SIDE / width, SIDE / height], numpy.float32)
        if points:
            coordinates = (numpy.array(points, numpy.float32) * scale)[None, None]
            kinds = numpy.array(labels, numpy.int64)[None, None]
        else:
            coordinates = numpy.zeros((1, 1, 0, 2), numpy.float32)
            kinds = numpy.zeros((1, 1, 0), numpy.int64)
        boxes = numpy.zeros((1, 0, 4), numpy.float32) if box is None else (numpy.array(box, numpy.float32).reshape(2, 2) * scale).reshape(1, 1, 4)
        feed = {"input_points": coordinates, "input_labels": kinds, "input_boxes": boxes}
        feed.update({f"image_embeddings.{index}": value for index, value in enumerate(self.embedding)})
        scores, masks = self.decoder.run(None, feed)[:2]
        scores, masks = scores[0, 0], masks[0, 0]
        best = int(numpy.argmax(scores))
        logits = resized(masks[best].astype(numpy.float32), height, width)
        return logits > 0, float(scores[best])


def object_prompt(matte, hint):
    if hint.get("box") is not None or hint.get("points"):
        points = [*hint.get("points", []), *hint.get("negative", [])]
        labels = [1] * len(hint.get("points", [])) + [0] * len(hint.get("negative", []))
        return points, labels, hint.get("box")
    mask = matte > 0.5
    point = deepest_point(mask)
    return ([point], [1], box_of(mask)) if point is not None else ([], [], None)
