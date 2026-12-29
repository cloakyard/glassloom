"""Compare the badge center relative to its tab. SwiftUI bars and Web targets differ in height."""
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2] / "scripts"))
native = runpy.run_path(str(ROOT.parents[2] / "scripts/check-mobile-bars.py"))
folder = ROOT.parent / "mobile-bars"
web = json.loads((ROOT / "web.json").read_text())
assert set(web) == {"chromium", "firefox", "webkit"}
for model, (width, height, scale) in native["SIZES"].items():
    runs = json.loads((folder / (model + ".json")).read_text())["modes"]
    errors = []
    for browser in web.values():
        cases = [r for r in browser["runs"] if r["width"] == width]
        assert sorted(row["mode"] for row in cases) == sorted(runs)
        for row in cases:
            mode = row["mode"]
            direction = -1 if mode == "rtl" else 1
            for key, stage in [("first", "initial"), ("second", "updated")]:
                frames = runs[mode]["frames"][stage]
                with Image.open(folder / model / f"{mode}-{stage}.png") as image:
                    masks = native["badge_boxes"](np.asarray(image.convert("RGB"),dtype=int),scale)
                tabs = [item for item in row[key] if "badge" in item]
                assert len(tabs) == len(masks) == 2
                for item, (x,y,w,h) in zip(tabs, masks[::direction]):
                    tx, ty, tw, th = frames[item["name"]]["frame"]
                    cx = tx + tw/2
                    # Native bands begin at the bottom 100 pt or below the iPad status line.
                    top = ty - (height - 100 if model == "iPhone-17" else 28)
                    cy = top + th/2
                    assert abs(cx - (item["x"] + item["width"]/2)) < .51
                    b = item["badge"]
                    assert b["hit"] and b["fits"] and not b["overlap"]
                    dx = b["x"] + b["width"]/2 - item["width"]/2
                    dy = b["y"] + b["height"]/2 - item["height"]/2
                    assert dx > 0 and dy < 0 and b["height"] >= 16
                    errors.append([dx - direction*(x+w/2-cx), dy - (y+h/2-cy), b["width"]-w, b["height"]-h,
                                   b["y"] - (y-top)])
    peak = np.max(np.abs(errors), axis=0)
    print(model, len(errors), "badges. Peak errors for center x, center y, width, height, top inset", peak.round(3))
