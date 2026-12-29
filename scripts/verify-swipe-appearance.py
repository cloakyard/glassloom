#!/usr/bin/env python3
"""Grade saved XCTest accessibility bounds, callbacks and unmodified captures."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]/"evidence/verification/swipe-motion/appearance"
COLORS = {"Pin": (0,91,175), "Later": (112,71,175), "Flag": (181,34,52)}
SCALES = {"iPhone-17": (402,874,3), "iPad-A16": (820,1180,2)}


def read(folder, key, model, labels):
    bounds = json.loads((folder/(key+"-bounds.json")).read_text())
    width, height, scale = SCALES[model]
    w, h, center = bounds.pop("viewport")
    if (w,h) != (width,height) or set(labels) != set(bounds):
        raise ValueError(f"{key} unexpected viewport or actions")
    with Image.open(folder/(key+".png")) as image:
        if image.size != (w*scale,h*scale):
            raise ValueError(f"{key} wrong scale")
        top = round((center-45)*scale)
        pixels = image.convert("RGB").crop((0,top,w*scale,top+90*scale))
    return np.array(pixels, dtype=np.int16), bounds, center


def shape(pixels, label, scale):
    # Fill the white glyphs between the two outside tint crossings.
    mask = np.max(abs(pixels-COLORS[label]),axis=2) <= 5
    if not mask.any():
        raise ValueError("Missing "+label)
    mask = np.logical_and(np.maximum.accumulate(mask,axis=1),
                          np.maximum.accumulate(mask[:,::-1],axis=1)[:,::-1])
    y,x = np.where(mask)
    rect = np.array([x.min(),y.min(),x.max()+1,y.max()+1])/scale
    return mask, rect


def compare(folder, model, scheme, edge, baseline=False):
    labels = ["Pin"] if edge=="leading" else ["Flag","Later"]
    scale = SCALES[model][2]
    def capture(kind):
        return read(folder, f"{model}-{scheme}-{kind}-{edge}", model, labels)
    native, ax, y = capture("native")
    web, targets, cy = capture("web")
    result = dict(model=model, scheme=scheme, edge=edge, actions={})
    result["rowMean"] = round(float(abs(native-web).mean()),3)
    result["face"] = web[45*scale,180*scale].tolist()
    if not baseline and max(abs(native[45*scale,180*scale]-web[45*scale,180*scale])) > 2:
        raise ValueError(f"Wrong face tint {result}")
    for label in labels:
        a, left = shape(native,label,scale)
        b, right = shape(web,label,scale)
        x, top, w, h = ax[label]
        if max(abs(left-[x,top-y+45,x+w,top+h-y+45])) > 1:
            raise ValueError("Native action does not match accessibility frame")
        x, top, w, h = targets[label]
        if (not all(np.isfinite([x,top,w,h])) or min(w,h)<44 or right[0]<x-1
                or right[2]>x+w+1 or abs(top+h/2-cy)>1):
            raise ValueError("Missing or undersized hit area")
        overlap = np.count_nonzero(a&b)/np.count_nonzero(a|b)
        error = float(max(abs(left-right)))
        region = np.s_[:,int(left[0]*scale):int(left[2]*scale)]
        # An empty painted tile must not pass a silhouette-only check.
        for sample in (native,web):
            text = np.all(sample[region]>220,axis=2) & a[region] & b[region]
            if np.count_nonzero(text)<12*scale*scale:
                raise ValueError("No visible label for "+label)
        if not baseline and (overlap<.96 or error>1):
            raise ValueError(f"{label}: {overlap}, {error}")
        result["actions"][label] = dict(overlap=round(overlap,5), errorPt=round(error,3),
                                        hitPt=[round(w,2),round(h,2)])
    return result


def verify(folder):
    results = []
    for model in SCALES:
        events = json.loads((folder/(model+"-events.json")).read_text())
        if (events["model"] != model or events["runtime"] != "com.apple.CoreSimulator.SimRuntime.iOS-27-3"
                or events["commands"] != [dict(label=label,focused=True) for label in ["Flag","Pin"]]*2):
            raise ValueError("Unexpected environment or command results")
        for scheme in ("light","dark"):
            for edge in ("leading","trailing"):
                results.append(dict(module=events["module"], **compare(folder,model,scheme,edge)))
    if len({row["module"] for row in results}) != 1:
        raise ValueError("Mixed packages")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=ROOT)
    args = parser.parse_args()
    if args.folder == ROOT:
        baseline = compare(ROOT/"before","iPhone-17","light","trailing",baseline=True)
        if min(item["errorPt"] for item in baseline["actions"].values()) < 9:
            raise ValueError("Expected the old strip to miss the outside gutters")
        print("Previous",json.dumps(baseline))
    for row in verify(args.folder):
        print(json.dumps(row))
