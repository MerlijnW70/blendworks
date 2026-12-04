import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy

from segment_models_run import Matte, Prompted, object_prompt, providers_for

NETWORK_EVENTS = ("socket.", "urllib.", "http.", "ftplib.", "smtplib.", "webbrowser.")


class NetworkRefused(PermissionError):
    pass


def deny_network(event, args):
    if event.startswith(NETWORK_EVENTS):
        raise NetworkRefused(f"network use while segmenting: {event}")


def part_prompt(part):
    points = [*part["points"], *part.get("negative", [])]
    return points, [1] * len(part["points"]) + [0] * len(part.get("negative", []))


def segment(request, providers):
    clock = {"began": time.perf_counter()}
    rgb = numpy.load(request["photo"])
    matte_model = Matte(os.path.join(request["models"], "birefnet"), providers)
    prompted = Prompted(os.path.join(request["models"], "sam2"), providers)
    clock["loaded"] = time.perf_counter()
    sys.addaudithook(deny_network)
    matte = matte_model(rgb)
    clock["matte"] = time.perf_counter()
    prompted.embed(rgb)
    points, labels, box = object_prompt(matte, request.get("hint", {}))
    selected, selected_score = prompted.predict(points, labels, box)
    clock["object"] = time.perf_counter()
    part_masks, part_scores = {}, []
    for index, part in enumerate(request.get("parts", [])):
        mask, score = prompted.predict(*part_prompt(part))
        part_masks[f"part{index}"] = mask
        part_scores.append(score)
    clock["parts"] = time.perf_counter()
    out = request["out"]
    numpy.save(os.path.join(out, "matte.npy"), matte)
    numpy.savez_compressed(os.path.join(out, "prompted.npz"), object=selected, **part_masks)
    used = matte_model.session.get_providers()[0]
    return {"ok": True, "provider": used, "object_score": selected_score, "object_prompt": {"points": points, "labels": labels, "box": box},
            "part_scores": part_scores, "seconds": {"load": round(clock["loaded"] - clock["began"], 3), "matte": round(clock["matte"] - clock["loaded"], 3),
                                                "object": round(clock["object"] - clock["matte"], 3), "parts": round(clock["parts"] - clock["object"], 3)}}


def main():
    with open(sys.argv[1], encoding="utf-8") as handle:
        request = json.load(handle)
    try:
        result = segment(request, providers_for(request.get("device", "auto")))
    except NetworkRefused as error:
        result = {"ok": False, "error": {"code": "segment_network", "message": str(error)}}
    except Exception as error:
        result = {"ok": False, "error": {"code": "segment_model", "message": f"{type(error).__name__}: {error}"}}
    with open(os.path.join(request["out"], "result.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle)


if __name__ == "__main__":
    main()
