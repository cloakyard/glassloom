#!/usr/bin/env python3
"""Replay palette placement and transactional color edits on both ARM64 guests."""

import argparse
import json
import runpy
from pathlib import Path

import numpy as np

MAC = runpy.run_path(str(Path(__file__).with_name("verify-desktop-palette.py")))
BASE = MAC["BASE"]
# Both guests edit the focused Red channel via Home/End. AppKit can
# increment a different channel through the accessibility action directly.
EXTRA = {
    **MAC["EXTRA"],
    "red-edit": (BASE["RED"], "Red"),
    "adjust": ([0, 80, 50, 120], "Red"),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def controls(row, windows):
    step, state = row["step"], row["status"]
    ax = []
    for peer in row["peers"]:
        role = peer["role"].lower()
        if role not in ("button", "slider"):
            assert not peer["focused"]
            continue
        ax.append(
            {
                **peer,
                "role": "AXButton" if role == "button" else "AXSlider",
                "label": peer["name"],
                "frame": peer["bounds"],
            }
        )
    names = [peer["label"] for peer in ax]
    assert len(names) == len(set(names))
    MAC["controls"]({"state": state, "step": step, "ax": ax}, EXTRA)
    bounds = {p["label"]: p["frame"] for p in ax}
    if state["details"]:
        x, y = BASE["PANELS"][step]
        assert bounds["Glass strength"] == [x + 14, y + 143, 236, 26]
        left, top, w, h = bounds["Done"]
        assert abs(left + w / 2 - (x + 132)) <= 1 and top == y + 174 and h == 28
        dialog = [("Tint details", [x, y, 264, 216])]
    elif state["presented"]:
        for i, name in enumerate(
            ("Red", "Green", "Blue", "Opacity")[: 3 if state["rgbOnly"] else 4]
        ):
            # At 1× the middle RGB track straddles a pixel. UIA rounds
            # the origin up and AT-SPI rounds down.
            y = (257, 298.5, 340)[i] if state["rgbOnly"] else 249 + 33 * i
            left, top, w, h = bounds[name]
            assert (left, w, h) == (74, 156, 26) and abs(top - y) <= 0.5, bounds[name]
        dialog = [("Tint", [8, 207, 264, 216])]
    else:
        dialog = []
    if not windows:
        assert [
            (p["name"], p["bounds"]) for p in row["peers"] if p["role"] == "dialog"
        ] == dialog
    return ax


def compare_swatch(image, step):
    # Pair each guest pixel with all four native samples in the same point.
    native = BASE["frame"](MAC["ARCHIVE"] / "swiftui" / f"light-{step}.png")
    assert native.shape == (1080, 1520, 3)
    peak = 0
    for x in (310, 450):
        sample = image[260:280, x - 15 : x + 15].astype(int)
        reference = native[520:560, 2 * x - 30 : 2 * x + 30].reshape(20, 2, 30, 2, 3)
        peak = max(peak, int(abs(reference - sample[:, None, :, None, :]).max()))
    assert peak <= 2, peak
    return peak


def check_paint(image, peers, step):
    # Sample the interior track clear of the editor's moving thumb.
    alpha = next((p["value"] for p in peers if p["label"] == "Opacity"), 0)
    band = image[357:366, 92:202].astype(int)
    blue = int((band[:, :, 2] - band[:, :, 0] > 110).sum())
    if alpha == 255:
        assert blue >= 600, blue
    elif alpha == 0:
        assert blue <= 30, blue
    else:
        assert 210 <= blue <= 380, blue
    for peer in peers:
        if peer["role"] != "AXSlider":
            continue
        x, y, w, _ = peer["frame"]
        edge = image[y : y + 2, x + 18 : x + w - 18].astype(int)
        ring = (edge[:, :, 2] - edge[:, :, 0] > 45).mean()
        expected = peer["focused"]
        assert ring > 0.6 if expected else ring < 0.1, (peer, ring)


def grade(root):
    host = read(root / "host.json")
    windows = host["os"] == "Windows 11"
    if windows:
        assert host["build"] and host["dpi"] == 96
    else:
        assert (
            host["machine"] == "aarch64"
            and host["backend"] == "x11"
            and host["scale"] == 1
        )
    folder = root / "palette"
    frames = read(folder / "states.json")
    expected = [s.split()[0] for s in plan()[0]["steps"]]
    assert [f["step"] for f in frames] == expected
    report = {
        "host": host,
        "frames": len(frames),
        "placements": {},
        "arrowWidthMAE": {},
        "pairedPixelPeak": {},
    }
    profiles = MAC["arrow_reference"]()
    reference = BASE["reference"](BASE["RECORD"] / "swiftui" / "light", "light")
    counts = (0, 0)
    footer = None
    rgb_only = False
    for row in frames:
        step = row["step"]
        path = folder / (step + ".png")
        try:
            image = BASE["frame"](path)
            assert image.shape == (540, 760, 3)
            assert abs(image[10, 10] - np.array([242, 243, 245])).max() <= 2
            state = row["status"]
            if step in ("rgb-mode", "restore-alpha"):
                rgb_only = not rgb_only
            assert state["rgbOnly"] == rgb_only
            peers = controls(row, windows)
            if step in BASE["PANELS"]:
                report["placements"][step] = BASE["swatch"](image, 1, step)
            else:
                check_paint(image, peers, step)
                samples = BASE["preview"](image, 1, step, state["selection"])
                if step in reference["previews"]:
                    assert (
                        np.max(abs(np.array(samples) - reference["previews"][step]))
                        <= 1
                    )
                    report["pairedPixelPeak"][step] = compare_swatch(image, step)
            if step in MAC["ARROWS"]:
                # The attachment darkens the guest's light backdrop. Reverse its
                # contrast polarity to use the same half-contrast measurement.
                strip = 255 - MAC["strip"](image, step, 1)
                widths = MAC["widths"](strip, 1)
                error = abs(widths - profiles).mean()
                assert round(float(error), 6) <= 2 and widths[0] > widths[-1] + 13, (
                    error
                )
                report["arrowWidthMAE"][step] = round(float(error), 3)
            current = image[495:529, 288:472]
            previous = counts
            counts = (
                counts[0] + int(step in ("accept", "accept-ax")),
                counts[1] + int(step in ("reset", "recovered")),
            )
            assert (state["commits"], state["resets"]) == counts
            if footer is not None:
                assert np.array_equal(current, footer) == (previous == counts), (
                    "status paint"
                )
            footer = current.copy()
        except AssertionError as error:
            raise AssertionError(f"{path}: {error}") from error
    return report


def plan():
    steps = []
    for line in (BASE["ROOT"] / "ports/palette.steps").read_text().splitlines():
        step, *args = line.split(":")
        steps.append(" ".join([step, *[k.replace("tab", "Tab") for k in args]]))
    steps += [
        "open-ax invoke Tint",
        "red-edit end",
        "host F5",
        "adjust home",
        "host-cancel invoke Cancel",
        "again-ax invoke Tint",
        "red-max end",
        "accept-ax invoke Done",
        "restore-alpha a",
        "alpha-open 100 450",
        "tab-green Tab",
        "tab-blue Tab",
        "tab-alpha Tab",
        "opaque end",
        "escape escape",
        "recovered 660 450",
    ]
    return [
        {
            "mode": "palette",
            "palette": True,
            "width": 760,
            "height": 540,
            "steps": steps,
        }
    ]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to check the archives")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--plan", type=Path)
    group.add_argument("--captures", type=Path)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    else:
        print(json.dumps(grade(args.captures), indent=2))
