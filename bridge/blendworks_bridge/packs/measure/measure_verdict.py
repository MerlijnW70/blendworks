UNUSABLE = {"coverage": 0.6, "occluded_share": 0.6, "edge_noise": 0.06, "axis_agreement": 0.35, "axis_shift": 0.15}
OCCLUDED = 0.15
CROSSED = 0.01


def verdict(confidence, kind):
    if confidence.get("coverage", 1.0) < UNUSABLE["coverage"]:
        return "unusable", "Less than 60 % of the axis or path lies on the segmented part: put the points on the part's centre line, from its start to its end, and crop it more tightly."
    if confidence.get("axis_agreement", 1.0) < UNUSABLE["axis_agreement"] or confidence.get("axis_shift", 0.0) > UNUSABLE["axis_shift"]:
        return "unusable", "The part's centre line does not run straight along the axis: check that the part is turned and that both axis points lie on it, or measure it as bent."
    if confidence["occluded_share"] > UNUSABLE["occluded_share"]:
        return "unusable", "Most of the part is hidden or fused with its neighbours: pick a photograph where it stands free, or a tighter crop."
    if confidence["edge_noise"] > UNUSABLE["edge_noise"]:
        return "unusable", "The edges are too ragged to read a profile: the background is too busy or the photograph too small; try segmentation cut, a tighter crop or another photograph."
    if confidence["occluded_share"] > OCCLUDED or confidence.get("crossed_share", 0.0) > CROSSED:
        side = "a hidden or notched side was replaced by the other one, and rows where a crossing member broke both edges were filled from the trend; crossings lists them" if kind == "turned" else "the member was fused with or hidden by another one and its own width was carried through"
        return "occluded", f"{round(100 * confidence['occluded_share'])} % of the part is occluded ({side}); check the overlay, and average a second photograph with views where it stands free."
    return "clean", "The profile follows both edges; use it as it is."
