#!/usr/bin/env python3
"""Summarize painted rows, edge backgrounds and pane widths in logical points."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

checks = runpy.run_path(str(Path(__file__).with_name("verify-scroll-bars.py")))
ROOT, rgb = checks["RECORD"], checks["rgb"]


def report(folder, platform):
    dark = "dark" in folder.parts
    mac = platform == "mac"
    scale = rgb(folder / "start.png").shape[1] / 720

    def frame(step):
        image = rgb(folder / (step + ".png"))
        return image[int(32*scale) if mac else 0:].astype(int)

    # Scan a flat column beside the captions. A cell color repeats every six
    # rows, so identify the connected run that contains the requested sample.
    def row(step, y, color):
        column = frame(step)[:, int(150*scale)]
        match = abs(column-color).max(axis=1) <= 3
        start = int(y*scale)
        assert match[start], (folder, step, y, color)
        stop = start
        while start and match[start-1]:
            start -= 1
        while stop < len(match) and match[stop]:
            stop += 1
        return [round(start/scale, 2), round(stop/scale, 2)]

    palette = checks["PALETTE"]
    ranges = {"first": row("start", 76, palette[0]), "centered": row("middle", 206, palette[4]),
              "last": row("end", 336, palette[5])}
    theme = "dark" if dark else "light"
    native = json.loads((ROOT / "swiftui" / theme / "frames.json").read_text())
    geometry = {r["step"]: r["frames"] for r in native}
    errors = []
    for name, step, index in (("first", "start", "0"), ("centered", "middle", "16"), ("last", "end", "47")):
        _, y, _, h = geometry[step][index]
        lo, hi = ranges[name]
        errors.extend([abs(lo-y), abs(hi-y-h)])
    assert max(errors) <= .5, (folder, ranges)

    def edge(step):
        image = frame(step)[:, int(150*scale):int(210*scale)]
        return np.concatenate((image[:int(56*scale)], image[int(356*scale):]))

    bare = edge("hidden")
    delta = {style: round(float(abs(edge(style)-bare).mean()), 2) for style in ("soft", "hard")}
    conditions = json.loads((folder / "conditions.json").read_text())["middle.png"] if mac else {}
    if conditions.get("reduceTransparency"):
        assert max(delta.values()) <= 1, (folder, delta)
    panel = [37, 37, 40] if dark else [243, 243, 245]
    widths = {}
    for step in ("inspect", "drag", "reopen", "leading", "rtl-drag", "close"):
        line = frame(step)[int(324*scale)]
        pixels = np.count_nonzero(abs(line-panel).max(axis=1) <= 2)
        widths[step] = round(pixels/scale, 2)
    assert abs(widths["inspect"] - geometry["inspect"]["panel"][2]) <= 1
    result = dict(appearance=theme, scale=scale, rows_pt=ranges, max_boundary_error_pt=round(max(errors), 2),
                  edge_mae_from_hidden_rgb=delta, inspector_widths_pt=widths)
    if mac:
        result["reduce_transparency"] = conditions["reduceTransparency"]
    if platform == "linux":
        history = json.loads((folder / "tree.json").read_text())
        result["focus"] = {r["step"]: next(c["name"] for c in r["controls"] if c["focused"])
                           for r in history if r["step"] in ("inspect", "drag", "dismiss", "done", "close")}
        result["strength"] = {r["step"]: round(c["value"], 2) for r in history
                              if r["step"] in ("faint", "dense", "reset")
                              for c in r["controls"] if c["name"] == "Glass strength"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--web", type=Path)
    parser.add_argument("--platform", choices=("mac", "windows", "linux"))
    args = parser.parse_args()
    if args.web:
        import contextlib
        import sys
        scores = {}
        for theme in ("light", "dark"):
            folder = args.web / theme
            with contextlib.redirect_stdout(sys.stderr):
                checks["check_reference"](ROOT / "swiftui" / theme, theme == "dark")
                checks["check_run"](folder, theme == "dark", expected_scale=1, safe_area=True)
            scores[theme] = report(folder, "web")
        print(json.dumps(scores))
        return
    for platform in [args.platform] if args.platform else ("mac", "windows", "linux"):
        root = ROOT / platform
        folders = sorted(f.parent for f in root.rglob("start.png"))
        assert len(folders) == (8 if platform == "linux" else 2), root
        results = {str(d.relative_to(root)): report(d, platform) for d in folders}
        output = root / "results.json"
        if args.write:
            output.write_text(json.dumps(results, indent=2) + "\n")
        else:
            assert json.loads(output.read_text()) == results, output
        print(platform, len(results), "palettes, maximum row boundary error",
              max(row["max_boundary_error_pt"] for row in results.values()), "pt")


if __name__ == "__main__":
    main()
