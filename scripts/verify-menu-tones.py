#!/usr/bin/env python3
"""Measure solid menu panels and their closed and open controls at 1×."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


# Freeze this split before inspecting the validation captures. The repeated
# black swatch only checks that the previous tint disappears on a redraw.
ANCHORS = "000000 202020 606060 a0a0a0 e0e0e0 ffffff ff0000 00ff00 0000ff".split()
VALIDATION = "252830 eee7d6 a3617a d59f36 4261c7 388fa3".split()
SWATCHES = ANCHORS + VALIDATION + [ANCHORS[0]]
STEPS = {"rest": "388fa3"}
for index, color in enumerate(SWATCHES):
    for phase in ("closed", "open"):
        STEPS[f"{phase}-{index:02d}-{color}"] = color
STEPS["finish"] = "000000"
# Fixed SwiftUI root at (93,105), 157 × 165 pt. Use pixel centers and
# exclude desktop shadows, which the native window capture omits.
Y, X = np.indices((165, 157)) + 0.5
DEPTH = 13 - np.hypot(np.maximum(abs(X-78.5)-65.5, 0), np.maximum(abs(Y-82.5)-69.5, 0))
PANEL = DEPTH >= 0
RIM = PANEL & (DEPTH < 2)
FACE = np.s_[9:123, 117:129]  # clear of text, chevrons, divider and border


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def read(path, theme, triggers=None):
    receipt = json.loads((path/"events.json").read_text())
    for key, expected in dict(sweep="menu-tones", key=True, scale=1, dark=theme == "dark",
                              increaseContrast=False, keyboardNavigation=False,
                              reduceMotion=True, reduceTransparency=True).items():
        require(receipt[key] == expected, f"{path} unexpected {key}")
    require([row["name"] for row in receipt["events"]] == list(STEPS), f"{path} event order")
    require({p.stem for p in path.glob("*.png")} == STEPS.keys(), f"{path} frames")
    retries = receipt.get("backdropRetries", {})
    for name, count in retries.items():
        require(name in STEPS and name.startswith("closed-") and count in (1, 2, 3),
                f"{path} invalid backdrop retry")
    panels = []
    for row in receipt["events"]:
        name = row["name"]
        source = path/f"{name}.png"
        require(row["actions"] == row["selection"] == 0 and not row["focused"], f"{source} interaction")
        with Image.open(source) as image:
            require(image.size == (640, 340), f"{source} size")
            frame = np.array(image.convert("RGB"), dtype=np.int16)
        expected = list(bytes.fromhex(STEPS[name]))
        require(abs(frame[180:200, 450:480]-expected).max() <= 1, f"{source} backdrop")
        if triggers is not None and name not in ("rest", "finish"):
            triggers.append(frame[78:102, 98:186].copy())
        panel = frame[105:270, 93:250]
        if not name.startswith("open-"):
            require(abs(panel-expected).max() <= 1, f"{source} stale panel")
            continue
        face = panel[FACE]
        require(np.ptp(face, axis=(0, 1)).max() <= 1, f"{source} uneven face")
        # Also detect a missing panel on backgrounds close to the face color.
        delta = panel[8:28, 15:113] - face[0, 0]
        ink = delta if theme == "dark" else -delta
        require((ink.min(axis=2) > 110).sum() >= 25, f"{source} missing first command")
        panels.append(panel.copy())
    require(np.array_equal(panels[0][PANEL], panels[-1][PANEL]), f"{path} black did not repeat")
    return receipt["os"], panels[:-1], retries


# Include the exterior corner pixels in this measurement. A clipped corner
# must count even where the nominal rounded rectangle has zero coverage.
DX = np.minimum(X, 157-X)
DY = np.minimum(Y, 165-Y)
CORNERS = (DX < 21) & (DY < 21) & (DEPTH < 3)
INNER = (np.minimum(DX, DY) == 1.5) & (np.maximum(DX, DY) >= 21)


def trigger_metrics(native, actual):
    # Bare left inset above most of the panel's shadow. Also measure every
    # pixel of the control so a missing label cannot win on a color match.
    patch = np.s_[5:10, 4:9]
    face = np.median(actual[patch], axis=(0, 1))
    label = actual[4:20, 11:61]
    arrow = actual[6:18, 69:81]

    # A stray pixel or the edge of the shadow is not a glyph.
    def ink_count(region):
        return int((abs(region-face).max(axis=2) > 50).sum())

    return dict(fill=round(float(abs(native[patch]-actual[patch]).mean()), 4),
                control=round(float(abs(native-actual).mean()), 4),
                label_pixels=ink_count(label), arrow_pixels=ink_count(arrow))


def compare(root, theme, finish=False):
    swift_triggers, gpui_triggers = ([], []) if finish else (None, None)
    os, reference, swift_retries = read(root/theme/"swiftui", theme, swift_triggers)
    platform, actual, gpui_retries = read(root/theme/"gpui", theme, gpui_triggers)
    require(platform == os, f"{theme} different operating systems")
    rows = {}
    if finish:
        for captures in (swift_triggers, gpui_triggers):
            require(np.array_equal(captures[:2], captures[-2:]), f"{theme} trigger did not repeat")
    for i, (color, a, b) in enumerate(zip(SWATCHES[:-1], reference, actual)):
        error = abs(a-b)
        rows[color] = dict(swiftui=a[FACE][0, 0].tolist(), gpui=b[FACE][0, 0].tolist(),
                           face=round(float(error[FACE].mean()), 4),
                           rim=round(float(error[RIM].mean()), 4),
                           panel=round(float(error[PANEL].mean()), 4))

        if finish:
            rows[color].update(corners=round(float(error[CORNERS].mean()), 4),
                               inner=round(float(error[INNER].mean()), 4))
            for j, state in enumerate(("closed", "open"), start=i*2):
                rows[color][state] = trigger_metrics(swift_triggers[j], gpui_triggers[j])

    def summarize(colors):
        keys = ["face", "rim", "panel"]
        if finish:
            keys += ["corners", "inner"]
        summary = {k: round(float(np.mean([rows[c][k] for c in colors])), 3) for k in keys}
        if finish:
            for state in ("closed", "open"):
                for key in ("fill", "control"):
                    summary[f"{state}_{key}"] = round(float(np.mean([rows[c][state][key] for c in colors])), 3)
        return summary

    return dict(os=os, retries=dict(swiftui=swift_retries, gpui=gpui_retries),
                anchors=summarize(ANCHORS), validation=summarize(VALIDATION), colors=rows)


def check(result, theme):
    # Absolute errors in 8-bit RGB. Never let a good average hide a missing
    # swatch or the old uniform gray fallback on an individual background.
    for color, row in result["colors"].items():
        require(max(abs(x-y) for x, y in zip(row["gpui"], row["swiftui"])) <= 2,
                f"{theme} {color} face")
        if "closed" in row:
            for state in ("closed", "open"):
                metrics = row[state]
                require(metrics["fill"] <= 3, f"{theme} {color} {state} trigger fill")
                for mark, minimum in (("label", 65), ("arrow", 10)):
                    require(metrics[f"{mark}_pixels"] >= minimum, f"{theme} {color} {state} missing {mark}")
    for group in ("anchors", "validation"):
        limits = dict(face=1, rim=6, panel=10)
        if "corners" in result[group]:
            limits.update(inner=1, corners=6.7, rim=3, closed_control=16, open_control=16)
        for key, limit in limits.items():
            require(result[group][key] <= limit, f"{theme} {group} {key} exceeds {limit}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--baseline", action="store_true", help="measure the original uniform gray panels")
    parser.add_argument("--finish", action="store_true", help="grade both trigger states, corners and inner rim")
    args = parser.parse_args()
    report = {theme: compare(args.root, theme, args.finish) for theme in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        require(json.loads(path.read_text()) == report, f"{path} changed")
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for theme, result in report.items():
        print("Menu tones", theme, "six validation colors, RGB MAE", result["validation"])
        if args.baseline:
            level = 248 if theme == "light" else 52
            require(all(row["gpui"] == [level]*3 for row in result["colors"].values()),
                    f"{theme} unexpected baseline")
        else:
            check(result, theme)
