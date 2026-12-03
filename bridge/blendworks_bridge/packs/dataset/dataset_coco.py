COCO_INFO = {"description": "Blendworks labelled renders", "version": "1.0"}


def coco_box(box):
    x0, y0, x1, y1 = box
    return [x0, y0, x1 - x0, y1 - y0]


def coco(frames, categories, level, width, height):
    images, annotations = [], []
    for image_id, frame in enumerate(frames, start=1):
        images.append({"id": image_id, "file_name": frame["files"]["image"], "width": width, "height": height})
        for item in frame[level]:
            annotation = {"id": len(annotations) + 1, "image_id": image_id, "category_id": item["class_id"], "segmentation": item["rle"],
                          "area": item["pixels"], "bbox": coco_box(item["box"]), "iscrowd": 0, "instance_id": item["id"],
                          "visible_fraction": item["visible_fraction"]}
            if "object" in item:
                annotation["object_id"] = item["object"]
            annotations.append(annotation)
    return {"info": COCO_INFO, "images": images, "annotations": annotations, "categories": categories}


def without_masks(frame):
    out = dict(frame)
    out["objects"] = [{key: value for key, value in item.items() if key != "rle"} for item in frame["objects"]]
    out["parts"] = [{key: value for key, value in item.items() if key != "rle"} for item in frame["parts"]]
    return out
